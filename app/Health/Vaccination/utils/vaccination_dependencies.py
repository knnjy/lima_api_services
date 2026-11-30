from fastapi import Depends

from app.Health.Vaccination.dao.vaccination_repository import (
    VaccinationRepository,
)
from app.Health.Vaccination.services.vaccination_service import VaccinationService
from app.common.connections.db.supabase_client import (
    create_authenticated_supabase_client,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    get_authenticated_farm_user,
)


def get_vaccination_service(
    context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
) -> VaccinationService:
    client = create_authenticated_supabase_client(
        context.authenticated_user.access_token
    )
    return VaccinationService(VaccinationRepository(client))
