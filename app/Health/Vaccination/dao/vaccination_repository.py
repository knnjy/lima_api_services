import logging
from collections.abc import Callable
from datetime import date
from uuid import UUID

import httpx
from postgrest._sync.request_builder import SyncSelectRequestBuilder
from postgrest.exceptions import APIError
from supabase import Client

from app.Health.Vaccination.dto.vaccination_schema import (
    VaccinationScheduleStatus,
)


logger = logging.getLogger(__name__)

_SCHEDULE_TARGET_SELECT = (
    "*, animal:animal!vaccination_schedule_animal_fk(species_id), "
    "animal_group:animal_group!vaccination_schedule_group_fk(species_id)"
)
_RECORD_TARGET_SELECT = (
    "*, animal:animal!vaccination_record_animal_fk(species_id), "
    "animal_group:animal_group!vaccination_record_group_fk(species_id)"
)
_SPECIES_MATCH_FILTER = "animal.not.is.null,animal_group.not.is.null"


class VaccinationDataAccessError(Exception):
    pass


class VaccinationSchedulePermissionError(Exception):
    pass


class VaccinationScheduleConstraintError(Exception):
    pass


class VaccinationRecordPermissionError(Exception):
    pass


class VaccinationRecordConstraintError(Exception):
    pass


class VaccinationScheduleUpdatePermissionError(Exception):
    pass


class VaccinationScheduleNotFoundError(Exception):
    pass


class VaccinationScheduleAlreadyUpdatedError(Exception):
    pass


class VaccinationRepository:
    def __init__(self, client: Client) -> None:
        self._client = client

    def list_schedules(
        self,
        farm_id: str,
        page: int,
        page_size: int,
        status: VaccinationScheduleStatus | None,
        due_from: date | None,
        due_to: date | None,
        vaccine_id: UUID | None,
        species_id: int | None,
        animal_id: UUID | None,
        animal_group_id: UUID | None,
    ) -> tuple[list[dict[str, object]], int]:
        def build_query(head: bool) -> SyncSelectRequestBuilder:
            selection = (
                _SCHEDULE_TARGET_SELECT if species_id is not None else "*"
            )
            query = (
                self._client.table("vaccination_schedule")
                .select(selection, count="exact", head=head)
                .eq("farm_id", farm_id)
                .is_("deleted_at", "null")
            )
            if status is not None:
                query = query.eq("status", status)
            if due_from is not None:
                query = query.gte("due_date", due_from.isoformat())
            if due_to is not None:
                query = query.lte("due_date", due_to.isoformat())
            if vaccine_id is not None:
                query = query.eq("vaccine_id", str(vaccine_id))
            if animal_id is not None:
                query = query.eq("animal_id", str(animal_id))
            if animal_group_id is not None:
                query = query.eq("animal_group_id", str(animal_group_id))
            if species_id is not None:
                query = (
                    query.eq("animal.species_id", species_id)
                    .eq("animal_group.species_id", species_id)
                    .or_(_SPECIES_MATCH_FILTER)
                )
            return query.order("due_date").order("schedule_id")

        return self._fetch_page(
            "vaccination_schedule",
            build_query,
            page,
            page_size,
        )

    def get_schedule(
        self,
        farm_id: str,
        schedule_id: UUID,
    ) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("vaccination_schedule")
                .select("*")
                .eq("farm_id", farm_id)
                .eq("schedule_id", str(schedule_id))
                .is_("deleted_at", "null")
                .limit(1)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Vaccination schedule lookup failed")
            raise VaccinationDataAccessError from exc
        return response.data[0] if response.data else None

    def create_schedule(
        self,
        schedule_data: dict[str, object],
    ) -> dict[str, object]:
        try:
            response = (
                self._client.table("vaccination_schedule")
                .insert(schedule_data)
                .select("*")
                .execute()
            )
        except APIError as exc:
            if exc.code == "42501":
                raise VaccinationSchedulePermissionError from exc
            if exc.code in {"23502", "23503", "23514"}:
                raise VaccinationScheduleConstraintError from exc
            logger.exception("Vaccination schedule creation failed")
            raise VaccinationDataAccessError from exc
        except httpx.HTTPError as exc:
            logger.exception("Vaccination schedule creation failed")
            raise VaccinationDataAccessError from exc

        if not response.data:
            logger.error("Vaccination schedule insert returned no row")
            raise VaccinationDataAccessError(
                "Vaccination schedule insert returned no row"
            )
        return response.data[0]

    def create_record(
        self,
        record_data: dict[str, object],
    ) -> dict[str, object]:
        try:
            response = (
                self._client.table("vaccination_record")
                .insert(record_data)
                .select("*")
                .execute()
            )
        except APIError as exc:
            if exc.code == "42501":
                raise VaccinationRecordPermissionError from exc
            if exc.code in {"22023", "22P02", "23502", "23503", "23505", "23514"}:
                raise VaccinationRecordConstraintError from exc
            logger.exception("Vaccination record creation failed")
            raise VaccinationDataAccessError from exc
        except httpx.HTTPError as exc:
            logger.exception("Vaccination record creation failed")
            raise VaccinationDataAccessError from exc

        if not response.data:
            logger.error("Vaccination record insert returned no row")
            raise VaccinationDataAccessError(
                "Vaccination record insert returned no row"
            )
        return response.data[0]

    def update_schedule_status(
        self,
        farm_id: str,
        schedule_id: UUID,
        update_data: dict[str, object],
    ) -> dict[str, object]:
        try:
            response = self._client.rpc(
                "update_vaccination_schedule_status",
                {
                    "p_farm_id": farm_id,
                    "p_schedule_id": str(schedule_id),
                    "p_status": update_data["status"],
                    "p_head_count_vaccinated": update_data.get(
                        "head_count_vaccinated"
                    ),
                    "p_vaccinated_on": update_data.get("vaccinated_on"),
                    "p_vaccinator": update_data.get("vaccinator"),
                    "p_outcome": update_data.get("outcome"),
                    "p_remarks": update_data.get("remarks"),
                },
            ).execute()
        except APIError as exc:
            if exc.code == "42501":
                raise VaccinationScheduleUpdatePermissionError from exc
            if exc.code == "P0002":
                raise VaccinationScheduleNotFoundError from exc
            if exc.code == "23505":
                raise VaccinationScheduleAlreadyUpdatedError from exc
            if exc.code in {"22023", "23502", "23503", "23514"}:
                raise VaccinationScheduleConstraintError from exc
            logger.exception("Vaccination schedule status update failed")
            raise VaccinationDataAccessError from exc
        except httpx.HTTPError as exc:
            logger.exception("Vaccination schedule status update failed")
            raise VaccinationDataAccessError from exc

        if not isinstance(response.data, dict):
            logger.error(
                "Vaccination schedule status update returned an invalid response"
            )
            raise VaccinationDataAccessError(
                "Vaccination schedule status update returned an invalid response"
            )
        return response.data

    def list_records(
        self,
        farm_id: str,
        page: int,
        page_size: int,
        vaccine_id: UUID | None,
        schedule_id: UUID | None,
        species_id: int | None,
        animal_id: UUID | None,
        animal_group_id: UUID | None,
        vaccinated_from: date | None,
        vaccinated_to: date | None,
    ) -> tuple[list[dict[str, object]], int]:
        def build_query(head: bool) -> SyncSelectRequestBuilder:
            selection = _RECORD_TARGET_SELECT if species_id is not None else "*"
            query = (
                self._client.table("vaccination_record")
                .select(selection, count="exact", head=head)
                .eq("farm_id", farm_id)
                .is_("deleted_at", "null")
            )
            if vaccine_id is not None:
                query = query.eq("vaccine_id", str(vaccine_id))
            if schedule_id is not None:
                query = query.eq("schedule_id", str(schedule_id))
            if animal_id is not None:
                query = query.eq("animal_id", str(animal_id))
            if animal_group_id is not None:
                query = query.eq("animal_group_id", str(animal_group_id))
            if vaccinated_from is not None:
                query = query.gte("vaccinated_on", vaccinated_from.isoformat())
            if vaccinated_to is not None:
                query = query.lte("vaccinated_on", vaccinated_to.isoformat())
            if species_id is not None:
                query = (
                    query.eq("animal.species_id", species_id)
                    .eq("animal_group.species_id", species_id)
                    .or_(_SPECIES_MATCH_FILTER)
                )
            return query.order("vaccinated_on", desc=True).order("vaccination_id")

        return self._fetch_page(
            "vaccination_record",
            build_query,
            page,
            page_size,
        )

    def get_record(
        self,
        farm_id: str,
        vaccination_id: UUID,
    ) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("vaccination_record")
                .select("*")
                .eq("farm_id", farm_id)
                .eq("vaccination_id", str(vaccination_id))
                .is_("deleted_at", "null")
                .limit(1)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Vaccination record lookup failed")
            raise VaccinationDataAccessError from exc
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
                logger.exception("%s list query failed", table_name)
                raise VaccinationDataAccessError from exc
            try:
                response = build_query(True).execute()
            except (APIError, httpx.HTTPError) as count_exc:
                logger.exception("%s count query failed", table_name)
                raise VaccinationDataAccessError from count_exc
            if response.count is None:
                logger.error("%s count query returned no total", table_name)
                raise VaccinationDataAccessError(
                    f"{table_name} count query returned no total"
                )
            return [], response.count
        except httpx.HTTPError as exc:
            logger.exception("%s list query failed", table_name)
            raise VaccinationDataAccessError from exc

        if response.count is None:
            logger.error("%s list query returned no total", table_name)
            raise VaccinationDataAccessError(
                f"{table_name} list query returned no total"
            )
        return response.data, response.count
