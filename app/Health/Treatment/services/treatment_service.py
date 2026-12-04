from datetime import date, datetime
from uuid import UUID

from app.Health.Treatment.dao.treatment_repository import (
    TreatmentDataAccessError,
    TreatmentScheduleAlreadyUpdatedError as ScheduleAlreadyUpdatedRepoError,
    TreatmentRepository,
    TreatmentScheduleConstraintError,
    TreatmentScheduleNotFoundError,
    TreatmentSchedulePermissionError,
    TreatmentScheduleUpdatePermissionError,
)
from app.Health.Treatment.dto.treatment_schema import (
    TreatmentLogListResponse,
    TreatmentLogResponse,
    TreatmentLogStatus,
    TreatmentScheduleCreate,
    TreatmentScheduleListResponse,
    TreatmentScheduleResponse,
    TreatmentScheduleStatus,
    TreatmentScheduleStatusUpdate,
    TreatmentScheduleStatusUpdateResponse,
    TreatmentType,
)
from app.common.dto.page_meta_dto import PageMeta
from app.common.dependencies.farm_access import FarmRoleMembership


class TreatmentUnavailableError(Exception):
    pass


class TreatmentFarmAccessDeniedError(Exception):
    pass


class TreatmentNotFoundError(Exception):
    pass


class TreatmentOwnerRequiredError(Exception):
    pass


class TreatmentMembershipUnavailableError(Exception):
    pass


class TreatmentScheduleInvalidError(Exception):
    pass


class TreatmentScheduleUpdateDeniedError(Exception):
    pass


class TreatmentScheduleUpdateNotFoundError(Exception):
    pass


class TreatmentScheduleAlreadyUpdatedError(Exception):
    pass


class TreatmentService:
    def __init__(self, repository: TreatmentRepository) -> None:
        self._repository = repository

    def create_schedule(
        self,
        farm_id: UUID,
        schedule: TreatmentScheduleCreate,
        memberships: list[FarmRoleMembership],
    ) -> TreatmentScheduleResponse:
        farm_id_string = str(farm_id)
        membership = next(
            (
                item
                for item in memberships
                if item.farm_id == farm_id_string
            ),
            None,
        )
        if membership is None:
            raise TreatmentFarmAccessDeniedError
        if membership.role_id != "1":
            raise TreatmentOwnerRequiredError
        if membership.membership_id is None:
            raise TreatmentMembershipUnavailableError

        schedule_data = schedule.model_dump(mode="json")
        schedule_data["farm_id"] = farm_id_string
        schedule_data["created_by"] = membership.membership_id
        try:
            row = self._repository.create_schedule(schedule_data)
        except TreatmentSchedulePermissionError as exc:
            raise TreatmentOwnerRequiredError from exc
        except TreatmentScheduleConstraintError as exc:
            raise TreatmentScheduleInvalidError from exc
        except TreatmentDataAccessError as exc:
            raise TreatmentUnavailableError from exc

        return TreatmentScheduleResponse.model_validate(row)

    def update_schedule_status(
        self,
        farm_id: UUID,
        treatment_schedule_id: UUID,
        update: TreatmentScheduleStatusUpdate,
        farm_ids: list[str],
    ) -> TreatmentScheduleStatusUpdateResponse:
        self._ensure_farm_access(farm_id, farm_ids)
        try:
            result = self._repository.update_schedule_status(
                str(farm_id),
                treatment_schedule_id,
                update.model_dump(mode="json"),
            )
        except TreatmentScheduleUpdatePermissionError as exc:
            raise TreatmentScheduleUpdateDeniedError from exc
        except TreatmentScheduleNotFoundError as exc:
            raise TreatmentScheduleUpdateNotFoundError from exc
        except ScheduleAlreadyUpdatedRepoError as exc:
            raise TreatmentScheduleAlreadyUpdatedError from exc
        except TreatmentScheduleConstraintError as exc:
            raise TreatmentScheduleInvalidError from exc
        except TreatmentDataAccessError as exc:
            raise TreatmentUnavailableError from exc
        return TreatmentScheduleStatusUpdateResponse.model_validate(result)

    def list_schedules(
        self,
        farm_id: UUID,
        farm_ids: list[str],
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
    ) -> TreatmentScheduleListResponse:
        self._ensure_farm_access(farm_id, farm_ids)
        try:
            rows, total = self._repository.list_schedules(
                str(farm_id),
                page,
                page_size,
                treatment_type,
                status,
                due_from,
                due_to,
                medicine_id,
                species_id,
                animal_id,
                animal_group_id,
            )
        except TreatmentDataAccessError as exc:
            raise TreatmentUnavailableError from exc

        return TreatmentScheduleListResponse(
            data=[TreatmentScheduleResponse.model_validate(row) for row in rows],
            meta=self._page_meta(page, page_size, total),
        )

    def get_schedule(
        self,
        farm_id: UUID,
        treatment_schedule_id: UUID,
        farm_ids: list[str],
    ) -> TreatmentScheduleResponse:
        self._ensure_farm_access(farm_id, farm_ids)
        try:
            row = self._repository.get_schedule(
                str(farm_id),
                treatment_schedule_id,
            )
        except TreatmentDataAccessError as exc:
            raise TreatmentUnavailableError from exc
        if row is None:
            raise TreatmentNotFoundError("Treatment schedule not found")
        return TreatmentScheduleResponse.model_validate(row)

    def list_logs(
        self,
        farm_id: UUID,
        farm_ids: list[str],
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
    ) -> TreatmentLogListResponse:
        self._ensure_farm_access(farm_id, farm_ids)
        try:
            rows, total = self._repository.list_logs(
                str(farm_id),
                page,
                page_size,
                treatment_type,
                status,
                medicine_id,
                symptom_id,
                observation_id,
                treatment_schedule_id,
                species_id,
                animal_id,
                animal_group_id,
                administered_from,
                administered_to,
                withdrawal_end_from,
                withdrawal_end_to,
            )
        except TreatmentDataAccessError as exc:
            raise TreatmentUnavailableError from exc

        return TreatmentLogListResponse(
            data=[TreatmentLogResponse.model_validate(row) for row in rows],
            meta=self._page_meta(page, page_size, total),
        )

    def get_log(
        self,
        farm_id: UUID,
        treatment_id: UUID,
        farm_ids: list[str],
    ) -> TreatmentLogResponse:
        self._ensure_farm_access(farm_id, farm_ids)
        try:
            row = self._repository.get_log(str(farm_id), treatment_id)
        except TreatmentDataAccessError as exc:
            raise TreatmentUnavailableError from exc
        if row is None:
            raise TreatmentNotFoundError("Treatment log not found")
        return TreatmentLogResponse.model_validate(row)

    @staticmethod
    def _ensure_farm_access(farm_id: UUID, farm_ids: list[str]) -> None:
        if str(farm_id) not in farm_ids:
            raise TreatmentFarmAccessDeniedError

    @staticmethod
    def _page_meta(page: int, page_size: int, total: int) -> PageMeta:
        return PageMeta(
            page=page,
            page_size=page_size,
            total=total,
            total_pages=(total + page_size - 1) // page_size,
        )
