from uuid import UUID

from fastapi import Depends, HTTPException, Path, Query, status

from app.Health.HealthReport.dto.health_observation_schema import (
    HealthObservationListResponse,
)
from app.Health.HealthReport.services.health_observation_service import (
    HealthObservationFarmAccessDeniedError,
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
    def list_by_farm_and_species(
        self,
        farm_id: UUID,
        species_id: int = Path(ge=1, le=32767),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=10, ge=1, le=50),
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        health_observation_service: HealthObservationService = Depends(
            get_health_observation_service
        ),
    ) -> HealthObservationListResponse:
        try:
            return health_observation_service.list_by_farm_and_species(
                farm_id,
                species_id,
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
