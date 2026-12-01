from datetime import date, datetime
from uuid import UUID

from fastapi import Depends, HTTPException, Query, status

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
from app.Health.Treatment.services.treatment_service import (
    TreatmentScheduleAlreadyUpdatedError,
    TreatmentFarmAccessDeniedError,
    TreatmentMembershipUnavailableError,
    TreatmentNotFoundError,
    TreatmentOwnerRequiredError,
    TreatmentScheduleInvalidError,
    TreatmentScheduleUpdateDeniedError,
    TreatmentScheduleUpdateNotFoundError,
    TreatmentService,
    TreatmentUnavailableError,
)
from app.Health.Treatment.utils.treatment_dependencies import (
    get_treatment_service,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    get_authenticated_farm_user,
)


class TreatmentController:
    def create_schedule(
        self,
        farm_id: UUID,
        schedule: TreatmentScheduleCreate,
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        treatment_service: TreatmentService = Depends(get_treatment_service),
    ) -> TreatmentScheduleResponse:
        try:
            return treatment_service.create_schedule(
                farm_id,
                schedule,
                context.memberships,
            )
        except TreatmentFarmAccessDeniedError as exc:
            raise self._farm_access_error() from exc
        except TreatmentOwnerRequiredError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only farm owners can create treatment schedules",
            ) from exc
        except TreatmentMembershipUnavailableError as exc:
            raise self._unavailable_error(
                "Farm owner membership is missing its identifier"
            ) from exc
        except TreatmentScheduleInvalidError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Treatment schedule references invalid farm data",
            ) from exc
        except TreatmentUnavailableError as exc:
            raise self._unavailable_error() from exc

    def list_schedules(
        self,
        farm_id: UUID,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=10, ge=1, le=50),
        treatment_type: TreatmentType | None = Query(default=None),
        status_filter: TreatmentScheduleStatus | None = Query(
            default=None,
            alias="status",
        ),
        due_from: date | None = Query(default=None),
        due_to: date | None = Query(default=None),
        medicine_id: UUID | None = Query(default=None),
        species_id: int | None = Query(default=None, ge=1, le=32767),
        animal_id: UUID | None = Query(default=None),
        animal_group_id: UUID | None = Query(default=None),
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        treatment_service: TreatmentService = Depends(get_treatment_service),
    ) -> TreatmentScheduleListResponse:
        self._validate_date_range(due_from, due_to)
        self._validate_target(animal_id, animal_group_id)
        try:
            return treatment_service.list_schedules(
                farm_id,
                [membership.farm_id for membership in context.memberships],
                page,
                page_size,
                treatment_type,
                status_filter,
                due_from,
                due_to,
                medicine_id,
                species_id,
                animal_id,
                animal_group_id,
            )
        except TreatmentFarmAccessDeniedError as exc:
            raise self._farm_access_error() from exc
        except TreatmentUnavailableError as exc:
            raise self._unavailable_error() from exc

    def get_schedule(
        self,
        farm_id: UUID,
        treatment_schedule_id: UUID,
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        treatment_service: TreatmentService = Depends(get_treatment_service),
    ) -> TreatmentScheduleResponse:
        try:
            return treatment_service.get_schedule(
                farm_id,
                treatment_schedule_id,
                [membership.farm_id for membership in context.memberships],
            )
        except TreatmentFarmAccessDeniedError as exc:
            raise self._farm_access_error() from exc
        except TreatmentNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        except TreatmentUnavailableError as exc:
            raise self._unavailable_error() from exc

    def update_schedule_status(
        self,
        farm_id: UUID,
        treatment_schedule_id: UUID,
        update: TreatmentScheduleStatusUpdate,
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        treatment_service: TreatmentService = Depends(get_treatment_service),
    ) -> TreatmentScheduleStatusUpdateResponse:
        try:
            return treatment_service.update_schedule_status(
                farm_id,
                treatment_schedule_id,
                update,
                [membership.farm_id for membership in context.memberships],
            )
        except TreatmentFarmAccessDeniedError as exc:
            raise self._farm_access_error() from exc
        except TreatmentScheduleUpdateDeniedError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to update this treatment schedule",
            ) from exc
        except TreatmentScheduleUpdateNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Treatment schedule not found",
            ) from exc
        except TreatmentScheduleAlreadyUpdatedError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Treatment schedule has already been completed",
            ) from exc
        except TreatmentScheduleInvalidError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Treatment schedule update contains invalid data",
            ) from exc
        except TreatmentUnavailableError as exc:
            raise self._unavailable_error() from exc

    def list_logs(
        self,
        farm_id: UUID,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=10, ge=1, le=50),
        treatment_type: TreatmentType | None = Query(default=None),
        status_filter: TreatmentLogStatus | None = Query(
            default=None,
            alias="status",
        ),
        medicine_id: UUID | None = Query(default=None),
        symptom_id: UUID | None = Query(default=None),
        observation_id: UUID | None = Query(default=None),
        treatment_schedule_id: UUID | None = Query(default=None),
        species_id: int | None = Query(default=None, ge=1, le=32767),
        animal_id: UUID | None = Query(default=None),
        animal_group_id: UUID | None = Query(default=None),
        administered_from: datetime | None = Query(default=None),
        administered_to: datetime | None = Query(default=None),
        withdrawal_end_from: date | None = Query(default=None),
        withdrawal_end_to: date | None = Query(default=None),
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        treatment_service: TreatmentService = Depends(get_treatment_service),
    ) -> TreatmentLogListResponse:
        self._validate_datetime_range(administered_from, administered_to)
        self._validate_date_range(withdrawal_end_from, withdrawal_end_to)
        self._validate_target(animal_id, animal_group_id)
        try:
            return treatment_service.list_logs(
                farm_id,
                [membership.farm_id for membership in context.memberships],
                page,
                page_size,
                treatment_type,
                status_filter,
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
        except TreatmentFarmAccessDeniedError as exc:
            raise self._farm_access_error() from exc
        except TreatmentUnavailableError as exc:
            raise self._unavailable_error() from exc

    def get_log(
        self,
        farm_id: UUID,
        treatment_id: UUID,
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        treatment_service: TreatmentService = Depends(get_treatment_service),
    ) -> TreatmentLogResponse:
        try:
            return treatment_service.get_log(
                farm_id,
                treatment_id,
                [membership.farm_id for membership in context.memberships],
            )
        except TreatmentFarmAccessDeniedError as exc:
            raise self._farm_access_error() from exc
        except TreatmentNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        except TreatmentUnavailableError as exc:
            raise self._unavailable_error() from exc

    @staticmethod
    def _validate_date_range(
        date_from: date | None,
        date_to: date | None,
    ) -> None:
        if date_from is not None and date_to is not None and date_from > date_to:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="The start date must be on or before the end date",
            )

    @staticmethod
    def _validate_datetime_range(
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> None:
        if date_from is None or date_to is None:
            return
        if (date_from.tzinfo is None) != (date_to.tzinfo is None):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Date-time range values must both include a timezone or neither",
            )
        if date_from > date_to:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="The start date-time must be on or before the end date-time",
            )

    @staticmethod
    def _validate_target(
        animal_id: UUID | None,
        animal_group_id: UUID | None,
    ) -> None:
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
    def _unavailable_error() -> HTTPException:
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Treatment service is unavailable",
        )
