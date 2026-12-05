import logging

import httpx
from postgrest.exceptions import APIError
from supabase import Client


logger = logging.getLogger(__name__)

class HealthObservationDataAccessError(Exception):
    pass


class HealthObservationPermissionError(Exception):
    pass


class HealthObservationConstraintError(Exception):
    pass


class HealthObservationStatusUpdatePermissionError(Exception):
    pass


class HealthObservationRepository:
    def __init__(self, client: Client) -> None:
        self._client = client

    def create(
        self,
        observation_data: dict[str, object],
    ) -> dict[str, object]:
        try:
            response = self._client.rpc(
                "create_health_observation_with_symptoms",
                {
                    "p_farm_id": observation_data["farm_id"],
                    "p_recorded_by": observation_data["recorded_by"],
                    "p_animal_id": observation_data.get("animal_id"),
                    "p_animal_group_id": observation_data.get("animal_group_id"),
                    "p_severity": observation_data["severity"],
                    "p_notes": observation_data.get("notes"),
                    "p_affected_count": observation_data["affected_count"],
                    "p_symptom_start_date": observation_data.get(
                        "symptom_start_date"
                    ),
                    "p_observed_at": observation_data.get("observed_at"),
                    "p_symptoms": observation_data["symptoms"],
                },
            ).execute()
        except APIError as exc:
            if exc.code == "42501":
                raise HealthObservationPermissionError from exc
            if exc.code in {"22023", "22P02", "23502", "23503", "23505", "23514"}:
                raise HealthObservationConstraintError from exc
            logger.exception("Health-observation creation failed")
            raise HealthObservationDataAccessError from exc
        except httpx.HTTPError as exc:
            logger.exception("Health-observation creation failed")
            raise HealthObservationDataAccessError from exc

        if (
            not isinstance(response.data, dict)
            or not isinstance(response.data.get("observation"), dict)
        ):
            logger.error("Health-observation creation returned an invalid response")
            raise HealthObservationDataAccessError(
                "Health-observation creation returned an invalid response"
            )
        return response.data["observation"]

    def update_status(
        self,
        farm_id: str,
        observation_id: str,
        status: str,
    ) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("health_observation")
                .update({"status": status})
                .eq("farm_id", farm_id)
                .eq("observation_id", observation_id)
                .is_("deleted_at", "null")
                .select("*")
                .execute()
            )
        except APIError as exc:
            if exc.code == "42501":
                raise HealthObservationStatusUpdatePermissionError from exc
            if exc.code in {"22023", "22P02", "23514"}:
                raise HealthObservationConstraintError from exc
            logger.exception("Health-observation status update failed")
            raise HealthObservationDataAccessError from exc
        except httpx.HTTPError as exc:
            logger.exception("Health-observation status update failed")
            raise HealthObservationDataAccessError from exc

        return response.data[0] if response.data else None

    def list_by_farm(
        self,
        farm_id: str,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, object]], int]:
        offset = (page - 1) * page_size
        try:
            response = (
                self._client.table("health_observation")
                .select("*", count="exact")
                .eq("farm_id", farm_id)
                .is_("deleted_at", "null")
                .order("observed_at", desc=True)
                .order("observation_id")
                .range(offset, offset + page_size - 1)
                .execute()
            )
        except APIError as exc:
            if exc.code == "PGRST103":
                return self._empty_page_with_total(farm_id)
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

    def get_detail_by_id(
        self,
        farm_id: str,
        observation_id: str,
    ) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("health_observation")
                .select(
                    "*, "
                    "animal:animal!health_observation_animal_fk(name,identifier_number), "
                    "animal_group:animal_group!health_observation_group_fk(group_name)"
                )
                .eq("farm_id", farm_id)
                .eq("observation_id", observation_id)
                .is_("deleted_at", "null")
                .limit(1)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Health-observation detail query failed")
            raise HealthObservationDataAccessError from exc

        if not response.data:
            return None

        observation = response.data[0]
        try:
            symptom_rows = (
                self._client.table("observation_symptom")
                .select(
                    "symptom_id,notes,symptom(name,name_english,name_filipino)"
                )
                .eq("observation_id", observation_id)
                .is_("deleted_at", "null")
                .execute()
                .data
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Health-observation symptom lookup failed")
            raise HealthObservationDataAccessError from exc

        recorded_by = observation.get("recorded_by")
        if not isinstance(recorded_by, str):
            logger.error(
                "Health-observation detail returned an invalid recorder membership ID"
            )
            raise HealthObservationDataAccessError(
                "Health-observation detail returned an invalid recorder membership ID"
            )
        recorded_by_name = self._get_membership_name(farm_id, recorded_by)

        animal = observation.get("animal")
        animal_group = observation.get("animal_group")
        symptoms = []
        for symptom_row in symptom_rows:
            symptom = symptom_row.get("symptom")
            if not isinstance(symptom, dict):
                logger.error(
                    "Health-observation symptom lookup returned an invalid relation"
                )
                raise HealthObservationDataAccessError(
                    "Health-observation symptom lookup returned an invalid relation"
                )
            symptoms.append(
                {
                    "symptom_id": symptom_row.get("symptom_id"),
                    "name": symptom.get("name"),
                    "name_english": symptom.get("name_english"),
                    "name_filipino": symptom.get("name_filipino"),
                    "notes": symptom_row.get("notes"),
                }
            )

        return {
            **observation,
            "recorded_by_name": recorded_by_name,
            "animal_name": (
                animal.get("name") if isinstance(animal, dict) else None
            ),
            "animal_identifier_number": (
                animal.get("identifier_number")
                if isinstance(animal, dict)
                else None
            ),
            "animal_group_name": (
                animal_group.get("group_name")
                if isinstance(animal_group, dict)
                else None
            ),
            "symptoms": symptoms,
        }

    def _get_membership_name(
        self,
        farm_id: str,
        membership_id: str,
    ) -> str | None:
        try:
            membership_response = (
                self._client.table("farm_membership")
                .select("user_id")
                .eq("farm_id", farm_id)
                .eq("id", membership_id)
                .limit(1)
                .execute()
            )
            if not membership_response.data:
                return None

            user_id = membership_response.data[0].get("user_id")
            if not isinstance(user_id, str):
                logger.error(
                    "Farm membership lookup returned an invalid user ID"
                )
                raise HealthObservationDataAccessError(
                    "Farm membership lookup returned an invalid user ID"
                )

            profile_response = (
                self._client.table("profile")
                .select("first_name,middle_name,last_name,suffix")
                .eq("user_id", user_id)
                .limit(1)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Health-observation recorder lookup failed")
            raise HealthObservationDataAccessError from exc

        if not profile_response.data:
            return None

        profile = profile_response.data[0]
        name_parts = (
            profile.get("first_name"),
            profile.get("middle_name"),
            profile.get("last_name"),
            profile.get("suffix"),
        )
        full_name = " ".join(
            part.strip()
            for part in name_parts
            if isinstance(part, str) and part.strip()
        )
        return full_name or None

    def _empty_page_with_total(
        self,
        farm_id: str,
    ) -> tuple[list[dict[str, object]], int]:
        try:
            response = (
                self._client.table("health_observation")
                .select("*", count="exact", head=True)
                .eq("farm_id", farm_id)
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
