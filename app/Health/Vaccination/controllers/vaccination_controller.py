from datetime import date, timedelta
from uuid import UUID

from fastapi import Depends, HTTPException, Query, status

from app.Health.Vaccination.dto.vaccination_schema import (
    VaccinationRecordCreate,
    VaccinationScheduleCreate,
    VaccinationRecordListResponse,
    VaccinationRecordResponse,
    VaccinationScheduleListResponse,
    VaccinationScheduleResponse,
    VaccinationScheduleStatusUpdate,
    VaccinationScheduleStatusUpdateResponse,
    VaccinationScheduleStatus,
)
from app.Health.Vaccination.services.vaccination_service import (
    VaccinationScheduleAlreadyUpdatedError,
    VaccinationFarmAccessDeniedError,
    VaccinationMembershipUnavailableError,
    VaccinationNotFoundError,
    VaccinationOwnerRequiredError,
    VaccinationScheduleInvalidError,
    VaccinationRecordInvalidError,
    VaccinationScheduleUpdateDeniedError,
    VaccinationScheduleUpdateNotFoundError,
    VaccinationService,
    VaccinationUnavailableError,
)
from app.Health.Vaccination.utils.vaccination_dependencies import (
    get_vaccination_service,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    get_authenticated_farm_user,
)


class VaccinationController:
    def create_record(
        self,
        farm_id: UUID,
        record: VaccinationRecordCreate,
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        vaccination_service: VaccinationService = Depends(
            get_vaccination_service
        ),
    ) -> VaccinationRecordResponse:
        try:
            return vaccination_service.create_record(
                farm_id,
                record,
                context.memberships,
            )
        except VaccinationFarmAccessDeniedError as exc:
            raise self._farm_access_error() from exc
        except VaccinationMembershipUnavailableError as exc:
            raise self._unavailable_error(
                "Farm membership is missing its identifier"
            ) from exc
        except VaccinationRecordInvalidError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Vaccination record references invalid farm data",
            ) from exc
        except VaccinationUnavailableError as exc:
            raise self._unavailable_error() from exc

    def create_schedule(
        self,
        farm_id: UUID,
        schedule: VaccinationScheduleCreate,
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        vaccination_service: VaccinationService = Depends(
            get_vaccination_service
        ),
    ) -> VaccinationScheduleResponse:
        try:
            return vaccination_service.create_schedule(
                farm_id,
                schedule,
                context.memberships,
            )
        except VaccinationFarmAccessDeniedError as exc:
            raise self._farm_access_error() from exc
        except VaccinationOwnerRequiredError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only farm owners can create vaccination schedules",
            ) from exc
        except VaccinationMembershipUnavailableError as exc:
            raise self._unavailable_error(
                "Farm owner membership is missing its identifier"
            ) from exc
        except VaccinationScheduleInvalidError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Vaccination schedule references invalid farm data",
            ) from exc
        except VaccinationUnavailableError as exc:
            raise self._unavailable_error() from exc

    def list_schedules(
        self,
        farm_id: UUID,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=10, ge=1, le=50),
        status_filter: VaccinationScheduleStatus | None = Query(
            default=None,
            alias="status",
        ),
        due_from: date | None = Query(default=None),
        due_to: date | None = Query(default=None),
        vaccine_id: UUID | None = Query(default=None),
        species_id: int | None = Query(default=None, ge=1, le=32767),
        animal_id: UUID | None = Query(default=None),
        animal_group_id: UUID | None = Query(default=None),
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        vaccination_service: VaccinationService = Depends(
            get_vaccination_service
        ),
    ) -> VaccinationScheduleListResponse:
        self._validate_filters(due_from, due_to, animal_id, animal_group_id)
        try:
            return vaccination_service.list_schedules(
                farm_id,
                [membership.farm_id for membership in context.memberships],
                page,
                page_size,
                status_filter,
                due_from,
                due_to,
                vaccine_id,
                species_id,
                animal_id,
                animal_group_id,
            )
        except VaccinationFarmAccessDeniedError as exc:
            raise self._farm_access_error() from exc
        except VaccinationUnavailableError as exc:
            raise self._unavailable_error() from exc

    def list_incoming_schedules(
        self,
        farm_id: UUID,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=10, ge=1, le=50),
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        vaccination_service: VaccinationService = Depends(
            get_vaccination_service
        ),
    ) -> VaccinationScheduleListResponse:
        today = date.today()
        try:
            return vaccination_service.list_schedules(
                farm_id,
                [membership.farm_id for membership in context.memberships],
                page,
                page_size,
                "pending",
                today,
                today + timedelta(days=3),
                None,
                None,
                None,
                None,
            )
        except VaccinationFarmAccessDeniedError as exc:
            raise self._farm_access_error() from exc
        except VaccinationUnavailableError as exc:
            raise self._unavailable_error() from exc

    def get_schedule(
        self,
        farm_id: UUID,
        schedule_id: UUID,
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        vaccination_service: VaccinationService = Depends(
            get_vaccination_service
        ),
    ) -> VaccinationScheduleResponse:
        try:
            return vaccination_service.get_schedule(
                farm_id,
                schedule_id,
                [membership.farm_id for membership in context.memberships],
            )
        except VaccinationFarmAccessDeniedError as exc:
            raise self._farm_access_error() from exc
        except VaccinationNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        except VaccinationUnavailableError as exc:
            raise self._unavailable_error() from exc

    def update_schedule_status(
        self,
        farm_id: UUID,
        schedule_id: UUID,
        update: VaccinationScheduleStatusUpdate,
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        vaccination_service: VaccinationService = Depends(
            get_vaccination_service
        ),
    ) -> VaccinationScheduleStatusUpdateResponse:
        try:
            return vaccination_service.update_schedule_status(
                farm_id,
                schedule_id,
                update,
                [membership.farm_id for membership in context.memberships],
            )
        except VaccinationFarmAccessDeniedError as exc:
            raise self._farm_access_error() from exc
        except VaccinationScheduleUpdateDeniedError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to update this vaccination schedule",
            ) from exc
        except VaccinationScheduleUpdateNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vaccination schedule not found",
            ) from exc
        except VaccinationScheduleAlreadyUpdatedError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Vaccination schedule has already been completed",
            ) from exc
        except VaccinationScheduleInvalidError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Vaccination schedule update contains invalid data",
            ) from exc
        except VaccinationUnavailableError as exc:
            raise self._unavailable_error() from exc

    def list_records(
        self,
        farm_id: UUID,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=10, ge=1, le=50),
        vaccine_id: UUID | None = Query(default=None),
        schedule_id: UUID | None = Query(default=None),
        species_id: int | None = Query(default=None, ge=1, le=32767),
        animal_id: UUID | None = Query(default=None),
        animal_group_id: UUID | None = Query(default=None),
        vaccinated_from: date | None = Query(default=None),
        vaccinated_to: date | None = Query(default=None),
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        vaccination_service: VaccinationService = Depends(
            get_vaccination_service
        ),
    ) -> VaccinationRecordListResponse:
        self._validate_filters(
            vaccinated_from,
            vaccinated_to,
            animal_id,
            animal_group_id,
        )
        try:
            return vaccination_service.list_records(
                farm_id,
                [membership.farm_id for membership in context.memberships],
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
        except VaccinationFarmAccessDeniedError as exc:
            raise self._farm_access_error() from exc
        except VaccinationUnavailableError as exc:
            raise self._unavailable_error() from exc

    def get_record(
        self,
        farm_id: UUID,
        vaccination_id: UUID,
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        vaccination_service: VaccinationService = Depends(
            get_vaccination_service
        ),
    ) -> VaccinationRecordResponse:
        try:
            return vaccination_service.get_record(
                farm_id,
                vaccination_id,
                [membership.farm_id for membership in context.memberships],
            )
        except VaccinationFarmAccessDeniedError as exc:
            raise self._farm_access_error() from exc
        except VaccinationNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        except VaccinationUnavailableError as exc:
            raise self._unavailable_error() from exc

    @staticmethod
    def _validate_filters(
        date_from: date | None,
        date_to: date | None,
        animal_id: UUID | None,
        animal_group_id: UUID | None,
    ) -> None:
        if date_from is not None and date_to is not None and date_from > date_to:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="The start date must be on or before the end date",
            )
        if animal_id is not None and animal_group_id is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Filter by either animal_id or animal_group_id, not both",
            )

    @staticmethod
    def _farm_access_error() -> HTTPException:
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this farm",
        )

    @staticmethod
    def _unavailable_error(
        detail: str = "Vaccination service is unavailable",
    ) -> HTTPException:
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=detail,
        )
