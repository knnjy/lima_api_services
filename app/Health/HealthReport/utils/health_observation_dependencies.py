from fastapi import Depends

from app.Health.HealthReport.dao.health_observation_repository import (
    HealthObservationRepository,
)
from app.Health.HealthReport.services.health_observation_service import (
    HealthObservationService,
)
from app.common.connections.db.supabase_client import (
    create_authenticated_supabase_client,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    get_authenticated_farm_user,
)


def get_health_observation_service(
    context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
) -> HealthObservationService:
    client = create_authenticated_supabase_client(
        context.authenticated_user.access_token
    )
    return HealthObservationService(HealthObservationRepository(client))
