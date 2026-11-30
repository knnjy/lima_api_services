import logging
from collections.abc import Callable
from datetime import date, datetime
from uuid import UUID

import httpx
from postgrest._sync.request_builder import SyncSelectRequestBuilder
from postgrest.exceptions import APIError
from supabase import Client

from app.Health.Treatment.dto.treatment_schema import (
    TreatmentLogStatus,
    TreatmentScheduleStatus,
    TreatmentType,
)


logger = logging.getLogger(__name__)

_SCHEDULE_TARGET_SELECT = (
    "*, animal:animal!treatment_schedule_animal_fk(species_id), "
    "animal_group:animal_group!treatment_schedule_group_fk(species_id)"
)
_LOG_TARGET_SELECT = (
    "*, animal:animal!treatment_log_animal_fk(species_id), "
    "animal_group:animal_group!treatment_log_group_fk(species_id)"
)
_SPECIES_MATCH_FILTER = "animal.not.is.null,animal_group.not.is.null"


class TreatmentDataAccessError(Exception):
    pass


class TreatmentRepository:
    def __init__(self, client: Client) -> None:
        self._client = client

    def list_schedules(
        self,
        farm_id: str,
        page: int,
        page_size: int,
        treatment_type: TreatmentType | None,
        status: TreatmentScheduleStatus | None,
        due_from: date | None,
        due_to: date | None,
        medicine_id: UUID | None,
        species_id: int | None,
        animal_id: UUID | None,
        animal_group_id: UUID | None,
    ) -> tuple[list[dict[str, object]], int]:
        def build_query(head: bool) -> SyncSelectRequestBuilder:
            selection = (
                _SCHEDULE_TARGET_SELECT if species_id is not None else "*"
            )
            query = (
                self._client.table("treatment_schedule")
                .select(selection, count="exact", head=head)
                .eq("farm_id", farm_id)
                .is_("deleted_at", "null")
            )
            if treatment_type is not None:
                query = query.eq("treatment_type", treatment_type)
            if status is not None:
                query = query.eq("status", status)
            if due_from is not None:
                query = query.gte("due_date", due_from.isoformat())
            if due_to is not None:
                query = query.lte("due_date", due_to.isoformat())
            if medicine_id is not None:
                query = query.eq("medicine_id", str(medicine_id))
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
            return query.order("due_date").order("treatment_schedule_id")

        return self._fetch_page(
            "treatment_schedule",
            build_query,
            page,
            page_size,
        )

    def get_schedule(
        self,
        farm_id: str,
        treatment_schedule_id: UUID,
    ) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("treatment_schedule")
                .select("*")
                .eq("farm_id", farm_id)
                .eq("treatment_schedule_id", str(treatment_schedule_id))
                .is_("deleted_at", "null")
                .limit(1)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Treatment schedule lookup failed")
            raise TreatmentDataAccessError from exc
        return response.data[0] if response.data else None

    def list_logs(
        self,
        farm_id: str,
        page: int,
        page_size: int,
        treatment_type: TreatmentType | None,
        status: TreatmentLogStatus | None,
        medicine_id: UUID | None,
        symptom_id: UUID | None,
        observation_id: UUID | None,
        treatment_schedule_id: UUID | None,
        species_id: int | None,
        animal_id: UUID | None,
        animal_group_id: UUID | None,
        administered_from: datetime | None,
        administered_to: datetime | None,
        withdrawal_end_from: date | None,
        withdrawal_end_to: date | None,
    ) -> tuple[list[dict[str, object]], int]:
        def build_query(head: bool) -> SyncSelectRequestBuilder:
            selection = _LOG_TARGET_SELECT if species_id is not None else "*"
            query = (
                self._client.table("treatment_log")
                .select(selection, count="exact", head=head)
                .eq("farm_id", farm_id)
                .is_("deleted_at", "null")
            )
            if treatment_type is not None:
                query = query.eq("treatment_type", treatment_type)
            if status is not None:
                query = query.eq("status", status)
            if medicine_id is not None:
                query = query.eq("medicine_id", str(medicine_id))
            if symptom_id is not None:
                query = query.eq("symptom_id", str(symptom_id))
            if observation_id is not None:
                query = query.eq("observation_id", str(observation_id))
            if treatment_schedule_id is not None:
                query = query.eq(
                    "treatment_schedule_id",
                    str(treatment_schedule_id),
                )
            if animal_id is not None:
                query = query.eq("animal_id", str(animal_id))
            if animal_group_id is not None:
                query = query.eq("animal_group_id", str(animal_group_id))
            if administered_from is not None:
                query = query.gte(
                    "administered_at",
                    administered_from.isoformat(),
                )
            if administered_to is not None:
                query = query.lte(
                    "administered_at",
                    administered_to.isoformat(),
                )
            if withdrawal_end_from is not None:
                query = query.gte(
                    "withdrawal_end_date",
                    withdrawal_end_from.isoformat(),
                )
            if withdrawal_end_to is not None:
                query = query.lte(
                    "withdrawal_end_date",
                    withdrawal_end_to.isoformat(),
                )
            if species_id is not None:
                query = (
                    query.eq("animal.species_id", species_id)
                    .eq("animal_group.species_id", species_id)
                    .or_(_SPECIES_MATCH_FILTER)
                )
            return query.order("administered_at", desc=True).order("treatment_id")

        return self._fetch_page(
            "treatment_log",
            build_query,
            page,
            page_size,
        )

    def get_log(
        self,
        farm_id: str,
        treatment_id: UUID,
    ) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("treatment_log")
                .select("*")
                .eq("farm_id", farm_id)
                .eq("treatment_id", str(treatment_id))
                .is_("deleted_at", "null")
                .limit(1)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Treatment log lookup failed")
            raise TreatmentDataAccessError from exc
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
                raise TreatmentDataAccessError from exc
            try:
                response = build_query(True).execute()
            except (APIError, httpx.HTTPError) as count_exc:
                logger.exception("%s count query failed", table_name)
                raise TreatmentDataAccessError from count_exc
            if response.count is None:
                logger.error("%s count query returned no total", table_name)
                raise TreatmentDataAccessError(
                    f"{table_name} count query returned no total"
                )
            return [], response.count
        except httpx.HTTPError as exc:
            logger.exception("%s list query failed", table_name)
            raise TreatmentDataAccessError from exc

        if response.count is None:
            logger.error("%s list query returned no total", table_name)
            raise TreatmentDataAccessError(
                f"{table_name} list query returned no total"
            )
        return response.data, response.count
