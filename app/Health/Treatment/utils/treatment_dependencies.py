from fastapi import Depends

from app.Health.Treatment.dao.treatment_repository import TreatmentRepository
from app.Health.Treatment.services.treatment_service import TreatmentService
from app.common.connections.db.supabase_client import (
    create_authenticated_supabase_client,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    get_authenticated_farm_user,
)


def get_treatment_service(
    context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
) -> TreatmentService:
    client = create_authenticated_supabase_client(
        context.authenticated_user.access_token
    )
    return TreatmentService(TreatmentRepository(client))
