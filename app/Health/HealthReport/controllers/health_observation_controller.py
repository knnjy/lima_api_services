from uuid import UUID

from fastapi import Depends, HTTPException, Query, status

from app.Health.HealthReport.dto.health_observation_schema import (
    HealthObservationListResponse,
    HealthObservationCreate,
    HealthObservationDetailResponse,
    HealthObservationResponse,
    HealthObservationStatusUpdate,
)
from app.Health.HealthReport.services.health_observation_service import (
    HealthObservationFarmAccessDeniedError,
    HealthObservationInvalidError,
    HealthObservationMembershipUnavailableError,
    HealthObservationNotFoundError,
    HealthObservationStatusUpdateDeniedError,
    HealthObservationService,
    HealthObservationUnavailableError,
)
from app.Health.HealthReport.utils.health_observation_dependencies import (
    get_health_observation_service,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    get_authenticated_farm_user,
)


class HealthObservationController:
    def create_observation(
        self,
        farm_id: UUID,
        observation: HealthObservationCreate,
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        health_observation_service: HealthObservationService = Depends(
            get_health_observation_service
        ),
    ) -> HealthObservationResponse:
        try:
            return health_observation_service.create_observation(
                farm_id,
                observation,
                context.memberships,
            )
        except HealthObservationFarmAccessDeniedError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this farm",
            ) from exc
        except HealthObservationMembershipUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Farm membership is missing its identifier",
            ) from exc
        except HealthObservationInvalidError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Health-observation data is invalid for this farm",
            ) from exc
        except HealthObservationUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Health-observation service is unavailable",
            ) from exc

    def get_detail(
        self,
        farm_id: UUID,
        observation_id: UUID,
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        health_observation_service: HealthObservationService = Depends(
            get_health_observation_service
        ),
    ) -> HealthObservationDetailResponse:
        try:
            return health_observation_service.get_detail(
                farm_id,
                observation_id,
                [membership.farm_id for membership in context.memberships],
            )
        except HealthObservationFarmAccessDeniedError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this farm",
            ) from exc
        except HealthObservationNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Health observation not found",
            ) from exc
        except HealthObservationUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Health-observation service is unavailable",
            ) from exc

    def update_status(
        self,
        farm_id: UUID,
        observation_id: UUID,
        update: HealthObservationStatusUpdate,
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        health_observation_service: HealthObservationService = Depends(
            get_health_observation_service
        ),
    ) -> HealthObservationResponse:
        try:
            return health_observation_service.update_status(
                farm_id,
                observation_id,
                update,
                [membership.farm_id for membership in context.memberships],
            )
        except HealthObservationFarmAccessDeniedError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this farm",
            ) from exc
        except HealthObservationStatusUpdateDeniedError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to update this health observation",
            ) from exc
        except HealthObservationNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Health observation not found",
            ) from exc
        except HealthObservationInvalidError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Health-observation status is invalid",
            ) from exc
        except HealthObservationUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Health-observation service is unavailable",
            ) from exc

    def list_by_farm(
        self,
        farm_id: UUID,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=10, ge=1, le=50),
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        health_observation_service: HealthObservationService = Depends(
            get_health_observation_service
        ),
    ) -> HealthObservationListResponse:
        try:
            return health_observation_service.list_by_farm(
                farm_id,
                [membership.farm_id for membership in context.memberships],
                page,
                page_size,
            )
        except HealthObservationFarmAccessDeniedError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this farm",
            ) from exc
        except HealthObservationUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Health-observation service is unavailable",
            ) from exc
