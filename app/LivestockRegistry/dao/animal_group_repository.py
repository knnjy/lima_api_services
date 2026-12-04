import logging

import httpx
from postgrest.exceptions import APIError
from supabase import Client


_GROUP_WITH_SPECIES_SELECT = (
    "*, species:species!animal_group_species_id_fkey(species_name)"
)
_GROUP_DETAILS_SELECT = (
    "*, "
    "species:species!animal_group_species_id_fkey(species_name), "
    "vaccinations:vaccination_record!vaccination_record_group_fk("
    "vaccination_id,schedule_id,created_by,vaccine_id,vaccinator,"
    "dosage_given,outcome,vaccinated_on,remarks,deleted_at)"
)

logger = logging.getLogger(__name__)


class AnimalGroupDataAccessError(Exception):
    pass


class AnimalGroupRepository:
    def __init__(self, client: Client) -> None:
        self._client = client

    def species_counts_by_farm(
        self,
        farm_id: str,
    ) -> list[dict[str, object]]:
        try:
            response = (
                self._client.table("animal_group_species_counts")
                .select(
                    "species_id,animal_count,animal_group_count,"
                    "total_animal_count,total_animal_group_count"
                )
                .eq("farm_id", farm_id)
                .order("species_id")
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Animal-group species-count query failed")
            raise AnimalGroupDataAccessError from exc
        return response.data

    def catalog_by_farm(self, farm_id: str) -> list[dict[str, object]]:
        try:
            response = (
                self._client.table("animal_group")
                .select("animal_group_id,species_id,group_name")
                .eq("farm_id", farm_id)
                .order("group_name")
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Animal-group catalog query failed")
            raise AnimalGroupDataAccessError from exc
        return response.data

    def list_by_farms(
        self,
        farm_ids: list[str],
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, object]], int]:
        offset = (page - 1) * page_size
        try:
            response = (
                self._client.table("animal_group")
                .select(_GROUP_WITH_SPECIES_SELECT, count="exact")
                .in_("farm_id", farm_ids)
                .order("created_at", desc=True)
                .range(offset, offset + page_size - 1)
                .execute()
            )
        except APIError as exc:
            if exc.code == "PGRST103":
                return self._empty_page_with_total(farm_ids)
            logger.exception("Animal-group list query failed")
            raise AnimalGroupDataAccessError from exc
        except httpx.HTTPError as exc:
            logger.exception("Animal-group list query failed")
            raise AnimalGroupDataAccessError from exc
        if response.count is None:
            logger.error("Animal-group list query returned no total count")
            raise AnimalGroupDataAccessError(
                "Animal-group list query returned no total count"
            )
        return response.data, response.count

    def _empty_page_with_total(
        self,
        farm_ids: list[str],
    ) -> tuple[list[dict[str, object]], int]:
        try:
            response = (
                self._client.table("animal_group")
                .select("animal_group_id", count="exact", head=True)
                .in_("farm_id", farm_ids)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Animal-group count query failed")
            raise AnimalGroupDataAccessError from exc
        if response.count is None:
            logger.error("Animal-group count query returned no total count")
            raise AnimalGroupDataAccessError(
                "Animal-group count query returned no total count"
            )
        return [], response.count

    def get_by_id(
        self,
        animal_group_id: str,
        farm_ids: list[str],
    ) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("animal_group")
                .select(_GROUP_WITH_SPECIES_SELECT)
                .eq("animal_group_id", animal_group_id)
                .in_("farm_id", farm_ids)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Animal-group lookup query failed")
            raise AnimalGroupDataAccessError from exc
        return response.data[0] if response.data else None

    def get_details_by_id(
        self,
        animal_group_id: str,
        farm_ids: list[str],
    ) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("animal_group")
                .select(_GROUP_DETAILS_SELECT)
                .eq("animal_group_id", animal_group_id)
                .in_("farm_id", farm_ids)
                .is_("vaccinations.deleted_at", "null")
                .order("vaccinated_on", desc=True, foreign_table="vaccinations")
                .order("vaccination_id", foreign_table="vaccinations")
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Animal-group details query failed")
            raise AnimalGroupDataAccessError from exc
        return response.data[0] if response.data else None

    def create(self, animal_group_data: dict[str, object]) -> dict[str, object]:
        try:
            response = (
                self._client.table("animal_group")
                .insert(animal_group_data)
                .select(_GROUP_WITH_SPECIES_SELECT)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            raise AnimalGroupDataAccessError from exc
        if not response.data:
            raise AnimalGroupDataAccessError("Animal group insert returned no row")
        return response.data[0]

    def update(
        self,
        animal_group_id: str,
        farm_ids: list[str],
        animal_group_data: dict[str, object],
    ) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("animal_group")
                .update(animal_group_data)
                .eq("animal_group_id", animal_group_id)
                .in_("farm_id", farm_ids)
                .select(_GROUP_WITH_SPECIES_SELECT)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Animal-group update query failed")
            raise AnimalGroupDataAccessError from exc
        return response.data[0] if response.data else None

    def delete(self, animal_group_id: str, farm_ids: list[str]) -> bool:
        try:
            response = (
                self._client.table("animal_group")
                .delete()
                .eq("animal_group_id", animal_group_id)
                .in_("farm_id", farm_ids)
                .select("animal_group_id")
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            raise AnimalGroupDataAccessError from exc
        return bool(response.data)
