from uuid import UUID

from app.Health.HealthReport.dao.health_observation_repository import (
    HealthObservationConstraintError,
    HealthObservationDataAccessError,
    HealthObservationPermissionError,
    HealthObservationRepository,
    HealthObservationStatusUpdatePermissionError,
)
from app.Health.HealthReport.dto.health_observation_schema import (
    HealthObservationCreate,
    HealthObservationDetailResponse,
    HealthObservationListResponse,
    HealthObservationResponse,
    HealthObservationStatusUpdate,
)
from app.common.dto.page_meta_dto import PageMeta
from app.common.dependencies.farm_access import FarmRoleMembership


class HealthObservationUnavailableError(Exception):
    pass


class HealthObservationFarmAccessDeniedError(Exception):
    pass


class HealthObservationMembershipUnavailableError(Exception):
    pass


class HealthObservationInvalidError(Exception):
    pass


class HealthObservationNotFoundError(Exception):
    pass


class HealthObservationStatusUpdateDeniedError(Exception):
    pass


class HealthObservationService:
    def __init__(self, repository: HealthObservationRepository) -> None:
        self._repository = repository

    def create_observation(
        self,
        farm_id: UUID,
        observation: HealthObservationCreate,
        memberships: list[FarmRoleMembership],
    ) -> HealthObservationResponse:
        farm_id_string = str(farm_id)
        membership = next(
            (item for item in memberships if item.farm_id == farm_id_string),
            None,
        )
        if membership is None:
            raise HealthObservationFarmAccessDeniedError
        if membership.membership_id is None:
            raise HealthObservationMembershipUnavailableError

        observation_data = observation.model_dump(
            mode="json",
            exclude_none=True,
        )
        observation_data["farm_id"] = farm_id_string
        observation_data["recorded_by"] = membership.membership_id
        try:
            row = self._repository.create(observation_data)
        except HealthObservationPermissionError as exc:
            raise HealthObservationFarmAccessDeniedError from exc
        except HealthObservationConstraintError as exc:
            raise HealthObservationInvalidError from exc
        except HealthObservationDataAccessError as exc:
            raise HealthObservationUnavailableError from exc
        return HealthObservationResponse.model_validate(row)

    def get_detail(
        self,
        farm_id: UUID,
        observation_id: UUID,
        farm_ids: list[str],
    ) -> HealthObservationDetailResponse:
        if str(farm_id) not in farm_ids:
            raise HealthObservationFarmAccessDeniedError

        try:
            row = self._repository.get_detail_by_id(
                str(farm_id),
                str(observation_id),
            )
        except HealthObservationDataAccessError as exc:
            raise HealthObservationUnavailableError from exc
        if row is None:
            raise HealthObservationNotFoundError
        return HealthObservationDetailResponse.model_validate(row)

    def update_status(
        self,
        farm_id: UUID,
        observation_id: UUID,
        update: HealthObservationStatusUpdate,
        farm_ids: list[str],
    ) -> HealthObservationResponse:
        if str(farm_id) not in farm_ids:
            raise HealthObservationFarmAccessDeniedError

        try:
            row = self._repository.update_status(
                str(farm_id),
                str(observation_id),
                update.status,
            )
        except HealthObservationStatusUpdatePermissionError as exc:
            raise HealthObservationStatusUpdateDeniedError from exc
        except HealthObservationConstraintError as exc:
            raise HealthObservationInvalidError from exc
        except HealthObservationDataAccessError as exc:
            raise HealthObservationUnavailableError from exc
        if row is None:
            raise HealthObservationNotFoundError
        return HealthObservationResponse.model_validate(row)

    def list_by_farm(
        self,
        farm_id: UUID,
        farm_ids: list[str],
        page: int,
        page_size: int,
    ) -> HealthObservationListResponse:
        if str(farm_id) not in farm_ids:
            raise HealthObservationFarmAccessDeniedError

        try:
            rows, total = self._repository.list_by_farm(
                str(farm_id),
                page,
                page_size,
            )
        except HealthObservationDataAccessError as exc:
            raise HealthObservationUnavailableError from exc

        return HealthObservationListResponse(
            data=[HealthObservationResponse.model_validate(row) for row in rows],
            meta=PageMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=(total + page_size - 1) // page_size,
            ),
        )
