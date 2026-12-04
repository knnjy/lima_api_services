import logging
from datetime import datetime, timezone

import httpx
from postgrest.exceptions import APIError
from supabase import Client


_ANIMAL_WITH_SPECIES_SELECT = (
    "*, species:species!animal_species_id_fkey(species_name)"
)
_ANIMAL_DETAILS_SELECT = (
    "*, "
    "species:species!animal_species_id_fkey(species_name), "
    "breed:breed!fk_animal_breed(breed_name), "
    "animal_group:animal_group!fk_animal_group(group_name), "
    "farm:farm!animal_farm_id_fkey(farm_name), "
    "vaccinations:vaccination_record!vaccination_record_animal_fk("
    "vaccination_id,schedule_id,created_by,vaccine_id,vaccinator,"
    "dosage_given,outcome,vaccinated_on,remarks,deleted_at)"
)

logger = logging.getLogger(__name__)


class AnimalDataAccessError(Exception):
    pass


class AnimalRepository:
    def __init__(self, client: Client) -> None:
        self._client = client

    def species_counts_by_farm(
        self,
        farm_id: str,
    ) -> list[dict[str, object]]:
        try:
            response = (
                self._client.table("animal_species_counts")
                .select("species_id,animal_count,total_animal_count")
                .eq("farm_id", farm_id)
                .order("species_id")
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Animal species-count query failed")
            raise AnimalDataAccessError from exc
        return response.data

    def catalog_by_farm(self, farm_id: str) -> list[dict[str, object]]:
        try:
            response = (
                self._client.table("animal")
                .select("animal_id,species_id,identifier_number,name")
                .eq("farm_id", farm_id)
                .is_("deleted_at", "null")
                .order("name")
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Animal catalog query failed")
            raise AnimalDataAccessError from exc
        return response.data

    def list_by_farms(
        self,
        farm_ids: list[str],
        species_id: int,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, object]], int]:
        offset = (page - 1) * page_size
        try:
            response = (
                self._client.table("animal")
                .select(_ANIMAL_WITH_SPECIES_SELECT, count="exact")
                .in_("farm_id", farm_ids)
                .eq("species_id", species_id)
                .is_("deleted_at", "null")
                .order("created_at", desc=True)
                .range(offset, offset + page_size - 1)
                .execute()
            )
        except APIError as exc:
            if exc.code == "PGRST103":
                return self._empty_page_with_total(farm_ids, species_id)
            logger.exception("Animal list query failed")
            raise AnimalDataAccessError from exc
        except httpx.HTTPError as exc:
            logger.exception("Animal list query failed")
            raise AnimalDataAccessError from exc
        if response.count is None:
            logger.error("Animal list query returned no total count")
            raise AnimalDataAccessError("Animal list query returned no total count")
        return response.data, response.count

    def _empty_page_with_total(
        self,
        farm_ids: list[str],
        species_id: int,
    ) -> tuple[list[dict[str, object]], int]:
        try:
            response = (
                self._client.table("animal")
                .select("animal_id", count="exact", head=True)
                .in_("farm_id", farm_ids)
                .eq("species_id", species_id)
                .is_("deleted_at", "null")
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Animal count query failed")
            raise AnimalDataAccessError from exc
        if response.count is None:
            logger.error("Animal count query returned no total count")
            raise AnimalDataAccessError("Animal count query returned no total count")
        return [], response.count

    def get_by_id(
        self,
        animal_id: str,
        farm_ids: list[str],
    ) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("animal")
                .select("*")
                .eq("animal_id", animal_id)
                .in_("farm_id", farm_ids)
                .is_("deleted_at", "null")
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            raise AnimalDataAccessError from exc
        return response.data[0] if response.data else None

    def get_details_by_id(
        self,
        animal_id: str,
        farm_ids: list[str],
    ) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("animal")
                .select(_ANIMAL_DETAILS_SELECT)
                .eq("animal_id", animal_id)
                .in_("farm_id", farm_ids)
                .is_("deleted_at", "null")
                .is_("vaccinations.deleted_at", "null")
                .order("vaccinated_on", desc=True, foreign_table="vaccinations")
                .order("vaccination_id", foreign_table="vaccinations")
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            raise AnimalDataAccessError from exc
        return response.data[0] if response.data else None

    def create(self, animal_data: dict[str, object]) -> dict[str, object]:
        try:
            response = (
                self._client.table("animal")
                .insert(animal_data)
                .select(_ANIMAL_WITH_SPECIES_SELECT)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Animal insert failed")
            raise AnimalDataAccessError from exc
        if not response.data:
            raise AnimalDataAccessError("Animal insert returned no row")
        return response.data[0]

    def update(
        self,
        animal_id: str,
        farm_ids: list[str],
        animal_data: dict[str, object],
    ) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("animal")
                .update(animal_data)
                .eq("animal_id", animal_id)
                .in_("farm_id", farm_ids)
                .is_("deleted_at", "null")
                .select(_ANIMAL_WITH_SPECIES_SELECT)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            raise AnimalDataAccessError from exc
        return response.data[0] if response.data else None

    def delete(self, animal_id: str, farm_ids: list[str]) -> bool:
        try:
            response = (
                self._client.table("animal")
                .update({"deleted_at": datetime.now(timezone.utc).isoformat()})
                .eq("animal_id", animal_id)
                .in_("farm_id", farm_ids)
                .is_("deleted_at", "null")
                .select("animal_id")
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            raise AnimalDataAccessError from exc
        return bool(response.data)
