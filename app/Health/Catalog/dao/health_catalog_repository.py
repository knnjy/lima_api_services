import logging
from collections.abc import Callable
from uuid import UUID

import httpx
from postgrest._sync.request_builder import SyncSelectRequestBuilder
from postgrest.exceptions import APIError
from supabase import Client


logger = logging.getLogger(__name__)

_SYMPTOM_SPECIES_EMBED = (
    "species:symptom_species("
    "symptom_species_id,species_id,is_serious,is_reportable,updated_at)"
)
_SYMPTOM_SPECIES_INNER_EMBED = (
    "species:symptom_species!inner("
    "symptom_species_id,species_id,is_serious,is_reportable,updated_at)"
)


class HealthCatalogDataAccessError(Exception):
    pass


class HealthCatalogRepository:
    def __init__(self, client: Client) -> None:
        self._client = client

    def list_symptoms(
        self,
        species_id: int | None,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, object]], int]:
        def build_query(head: bool) -> SyncSelectRequestBuilder:
            relation = (
                _SYMPTOM_SPECIES_INNER_EMBED
                if species_id is not None
                else _SYMPTOM_SPECIES_EMBED
            )
            query = (
                self._client.table("symptom")
                .select(f"*, {relation}", count="exact", head=head)
            )
            if species_id is not None:
                query = query.eq("species.species_id", species_id)
            return query.order("name").order("symptom_id")

        return self._fetch_page("symptom", build_query, page, page_size)

    def get_symptom(self, symptom_id: UUID) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("symptom")
                .select(f"*, {_SYMPTOM_SPECIES_EMBED}")
                .eq("symptom_id", str(symptom_id))
                .limit(1)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Symptom catalog lookup failed")
            raise HealthCatalogDataAccessError from exc
        return response.data[0] if response.data else None

    def list_vaccines(
        self,
        species_id: int | None,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, object]], int]:
        def build_query(head: bool) -> SyncSelectRequestBuilder:
            query = (
                self._client.table("vaccine")
                .select(
                    "vaccine_id, name, name_filipino, species_id, description, updated_at",
                    count="exact",
                    head=head,
                )
            )
            if species_id is not None:
                query = query.or_(
                    f"species_id.is.null,species_id.eq.{species_id}"
                )
            return query.order("name").order("vaccine_id")

        return self._fetch_page("vaccine", build_query, page, page_size)

    def get_vaccine(self, vaccine_id: UUID) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("vaccine")
                .select("*")
                .eq("vaccine_id", str(vaccine_id))
                .limit(1)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Vaccine catalog lookup failed")
            raise HealthCatalogDataAccessError from exc
        return response.data[0] if response.data else None

    def list_medicines(
        self,
        search: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, object]], int]:
        def build_query(head: bool) -> SyncSelectRequestBuilder:
            query = (
                self._client.table("medicine")
                .select("*", count="exact", head=head)
            )
            if search:
                query = query.ilike("name", f"%{search}%")
            return query.order("name").order("medicine_id")

        return self._fetch_page("medicine", build_query, page, page_size)

    def get_medicine(self, medicine_id: UUID) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("medicine")
                .select("*")
                .eq("medicine_id", str(medicine_id))
                .limit(1)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Medicine catalog lookup failed")
            raise HealthCatalogDataAccessError from exc
        return response.data[0] if response.data else None

    @staticmethod
    def _fetch_page(
        table_name: str,
        build_query: Callable[[bool], SyncSelectRequestBuilder],
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, object]], int]:
        offset = (page - 1) * page_size
        try:
            response = (
                build_query(False)
                .range(offset, offset + page_size - 1)
                .execute()
            )
        except APIError as exc:
            if exc.code != "PGRST103":
                logger.exception("%s catalog list query failed", table_name)
                raise HealthCatalogDataAccessError from exc
            try:
                response = build_query(True).execute()
            except (APIError, httpx.HTTPError) as count_exc:
                logger.exception("%s catalog count query failed", table_name)
                raise HealthCatalogDataAccessError from count_exc
            if response.count is None:
                logger.error("%s catalog count query returned no total", table_name)
                raise HealthCatalogDataAccessError(
                    f"{table_name} catalog count query returned no total"
                )
            return [], response.count
        except httpx.HTTPError as exc:
            logger.exception("%s catalog list query failed", table_name)
            raise HealthCatalogDataAccessError from exc

        if response.count is None:
            logger.error("%s catalog list query returned no total", table_name)
            raise HealthCatalogDataAccessError(
                f"{table_name} catalog list query returned no total"
            )
        return response.data, response.count
