from datetime import date
from uuid import UUID

from app.Health.Vaccination.dao.vaccination_repository import (
    VaccinationDataAccessError,
    VaccinationRecordConstraintError,
    VaccinationRecordPermissionError,
    VaccinationRepository,
    VaccinationScheduleAlreadyUpdatedError as ScheduleAlreadyUpdatedRepoError,
    VaccinationScheduleConstraintError,
    VaccinationScheduleNotFoundError,
    VaccinationSchedulePermissionError,
    VaccinationScheduleUpdatePermissionError,
)
from app.Health.Vaccination.dto.vaccination_schema import (
    VaccinationScheduleCreate,
    VaccinationRecordListResponse,
    VaccinationRecordResponse,
    VaccinationScheduleListResponse,
    VaccinationScheduleResponse,
    VaccinationScheduleStatusUpdate,
    VaccinationRecordCreate,
    VaccinationScheduleStatusUpdateResponse,
    VaccinationScheduleStatus,
)
from app.common.dto.page_meta_dto import PageMeta
from app.common.dependencies.farm_access import FarmRoleMembership


class VaccinationUnavailableError(Exception):
    pass


class VaccinationFarmAccessDeniedError(Exception):
    pass


class VaccinationNotFoundError(Exception):
    pass


class VaccinationOwnerRequiredError(Exception):
    pass


class VaccinationScheduleInvalidError(Exception):
    pass


class VaccinationRecordInvalidError(Exception):
    pass


class VaccinationScheduleUpdateDeniedError(Exception):
    pass


class VaccinationScheduleUpdateNotFoundError(Exception):
    pass


class VaccinationScheduleAlreadyUpdatedError(Exception):
    pass


class VaccinationMembershipUnavailableError(Exception):
    pass


class VaccinationService:
    def __init__(self, repository: VaccinationRepository) -> None:
        self._repository = repository

    def list_schedules(
        self,
        farm_id: UUID,
        farm_ids: list[str],
        page: int,
        page_size: int,
        status: VaccinationScheduleStatus | None,
        due_from: date | None,
        due_to: date | None,
        vaccine_id: UUID | None,
        species_id: int | None,
        animal_id: UUID | None,
        animal_group_id: UUID | None,
    ) -> VaccinationScheduleListResponse:
        self._ensure_farm_access(farm_id, farm_ids)
        try:
            rows, total = self._repository.list_schedules(
                str(farm_id),
                page,
                page_size,
                status,
                due_from,
                due_to,
                vaccine_id,
                species_id,
                animal_id,
                animal_group_id,
            )
        except VaccinationDataAccessError as exc:
            raise VaccinationUnavailableError from exc

        return VaccinationScheduleListResponse(
            data=[VaccinationScheduleResponse.model_validate(row) for row in rows],
            meta=self._page_meta(page, page_size, total),
        )

    def get_schedule(
        self,
        farm_id: UUID,
        schedule_id: UUID,
        farm_ids: list[str],
    ) -> VaccinationScheduleResponse:
        self._ensure_farm_access(farm_id, farm_ids)
        try:
            row = self._repository.get_schedule(str(farm_id), schedule_id)
        except VaccinationDataAccessError as exc:
            raise VaccinationUnavailableError from exc
        if row is None:
            raise VaccinationNotFoundError("Vaccination schedule not found")
        return VaccinationScheduleResponse.model_validate(row)

    def update_schedule_status(
        self,
        farm_id: UUID,
        schedule_id: UUID,
        update: VaccinationScheduleStatusUpdate,
        farm_ids: list[str],
    ) -> VaccinationScheduleStatusUpdateResponse:
        self._ensure_farm_access(farm_id, farm_ids)
        try:
            result = self._repository.update_schedule_status(
                str(farm_id),
                schedule_id,
                update.model_dump(mode="json"),
            )
        except VaccinationScheduleUpdatePermissionError as exc:
            raise VaccinationScheduleUpdateDeniedError from exc
        except VaccinationScheduleNotFoundError as exc:
            raise VaccinationScheduleUpdateNotFoundError from exc
        except ScheduleAlreadyUpdatedRepoError as exc:
            raise VaccinationScheduleAlreadyUpdatedError from exc
        except VaccinationScheduleConstraintError as exc:
            raise VaccinationScheduleInvalidError from exc
        except VaccinationDataAccessError as exc:
            raise VaccinationUnavailableError from exc
        return VaccinationScheduleStatusUpdateResponse.model_validate(result)

    def create_schedule(
        self,
        farm_id: UUID,
        schedule: VaccinationScheduleCreate,
        memberships: list[FarmRoleMembership],
    ) -> VaccinationScheduleResponse:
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
            raise VaccinationFarmAccessDeniedError
        if membership.role_id != "1":
            raise VaccinationOwnerRequiredError
        if membership.membership_id is None:
            raise VaccinationMembershipUnavailableError

        schedule_data = schedule.model_dump(mode="json")
        schedule_data["farm_id"] = farm_id_string
        schedule_data["created_by"] = membership.membership_id
        try:
            row = self._repository.create_schedule(schedule_data)
        except VaccinationSchedulePermissionError as exc:
            raise VaccinationOwnerRequiredError from exc
        except VaccinationScheduleConstraintError as exc:
            raise VaccinationScheduleInvalidError from exc
        except VaccinationDataAccessError as exc:
            raise VaccinationUnavailableError from exc

        return VaccinationScheduleResponse.model_validate(row)

    def create_record(
        self,
        farm_id: UUID,
        record: VaccinationRecordCreate,
        memberships: list[FarmRoleMembership],
    ) -> VaccinationRecordResponse:
        farm_id_string = str(farm_id)
        membership = next(
            (item for item in memberships if item.farm_id == farm_id_string),
            None,
        )
        if membership is None:
            raise VaccinationFarmAccessDeniedError
        if membership.membership_id is None:
            raise VaccinationMembershipUnavailableError

        record_data = record.model_dump(mode="json", exclude_none=True)
        record_data["farm_id"] = farm_id_string
        record_data["created_by"] = membership.membership_id
        try:
            row = self._repository.create_record(record_data)
        except VaccinationRecordPermissionError as exc:
            raise VaccinationFarmAccessDeniedError from exc
        except VaccinationRecordConstraintError as exc:
            raise VaccinationRecordInvalidError from exc
        except VaccinationDataAccessError as exc:
            raise VaccinationUnavailableError from exc

        return VaccinationRecordResponse.model_validate(row)

    def list_records(
        self,
        farm_id: UUID,
        farm_ids: list[str],
        page: int,
        page_size: int,
        vaccine_id: UUID | None,
        schedule_id: UUID | None,
        species_id: int | None,
        animal_id: UUID | None,
        animal_group_id: UUID | None,
        vaccinated_from: date | None,
        vaccinated_to: date | None,
    ) -> VaccinationRecordListResponse:
        self._ensure_farm_access(farm_id, farm_ids)
        try:
            rows, total = self._repository.list_records(
                str(farm_id),
                page,
                page_size,
                vaccine_id,
                schedule_id,
                species_id,
                animal_id,
                animal_group_id,
                vaccinated_from,
                vaccinated_to,
            )
        except VaccinationDataAccessError as exc:
            raise VaccinationUnavailableError from exc

        return VaccinationRecordListResponse(
            data=[VaccinationRecordResponse.model_validate(row) for row in rows],
            meta=self._page_meta(page, page_size, total),
        )

    def get_record(
        self,
        farm_id: UUID,
        vaccination_id: UUID,
        farm_ids: list[str],
    ) -> VaccinationRecordResponse:
        self._ensure_farm_access(farm_id, farm_ids)
        try:
            row = self._repository.get_record(str(farm_id), vaccination_id)
        except VaccinationDataAccessError as exc:
            raise VaccinationUnavailableError from exc
        if row is None:
            raise VaccinationNotFoundError("Vaccination record not found")
        return VaccinationRecordResponse.model_validate(row)

    @staticmethod
    def _ensure_farm_access(farm_id: UUID, farm_ids: list[str]) -> None:
        if str(farm_id) not in farm_ids:
            raise VaccinationFarmAccessDeniedError

    @staticmethod
    def _page_meta(page: int, page_size: int, total: int) -> PageMeta:
        return PageMeta(
            page=page,
            page_size=page_size,
            total=total,
            total_pages=(total + page_size - 1) // page_size,
        )
