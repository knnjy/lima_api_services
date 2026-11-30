import logging

import httpx
from postgrest.exceptions import APIError
from supabase import Client


logger = logging.getLogger(__name__)

_OBSERVATION_SELECT = (
    "*, "
    "animal:animal!health_observation_animal_fk(species_id), "
    "animal_group:animal_group!health_observation_group_fk(species_id)"
)
_SPECIES_MATCH_FILTER = "animal.not.is.null,animal_group.not.is.null"


class HealthObservationDataAccessError(Exception):
    pass


class HealthObservationRepository:
    def __init__(self, client: Client) -> None:
        self._client = client

    def list_by_farm_and_species(
        self,
        farm_id: str,
        species_id: int,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, object]], int]:
        offset = (page - 1) * page_size
        try:
            response = (
                self._client.table("health_observation")
                .select(_OBSERVATION_SELECT, count="exact")
                .eq("farm_id", farm_id)
                .eq("animal.species_id", species_id)
                .eq("animal_group.species_id", species_id)
                .or_(_SPECIES_MATCH_FILTER)
                .is_("deleted_at", "null")
                .order("observed_at", desc=True)
                .order("observation_id")
                .range(offset, offset + page_size - 1)
                .execute()
            )
        except APIError as exc:
            if exc.code == "PGRST103":
                return self._empty_page_with_total(farm_id, species_id)
            logger.exception("Health-observation list query failed")
            raise HealthObservationDataAccessError from exc
        except httpx.HTTPError as exc:
            logger.exception("Health-observation list query failed")
            raise HealthObservationDataAccessError from exc

        if response.count is None:
            logger.error("Health-observation list query returned no total count")
            raise HealthObservationDataAccessError(
                "Health-observation list query returned no total count"
            )
        return response.data, response.count

    def _empty_page_with_total(
        self,
        farm_id: str,
        species_id: int,
    ) -> tuple[list[dict[str, object]], int]:
        try:
            response = (
                self._client.table("health_observation")
                .select(_OBSERVATION_SELECT, count="exact", head=True)
                .eq("farm_id", farm_id)
                .eq("animal.species_id", species_id)
                .eq("animal_group.species_id", species_id)
                .or_(_SPECIES_MATCH_FILTER)
                .is_("deleted_at", "null")
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Health-observation count query failed")
            raise HealthObservationDataAccessError from exc

        if response.count is None:
            logger.error("Health-observation count query returned no total count")
            raise HealthObservationDataAccessError(
                "Health-observation count query returned no total count"
            )
        return [], response.count
