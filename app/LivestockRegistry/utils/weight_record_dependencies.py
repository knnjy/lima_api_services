from fastapi import Depends

from app.LivestockRegistry.dao.animal_group_repository import (
    AnimalGroupRepository,
)
from app.LivestockRegistry.dao.animal_repository import AnimalRepository
from app.LivestockRegistry.dao.weight_record_repository import (
    WeightRecordRepository,
)
from app.LivestockRegistry.services.weight_record_service import (
    WeightRecordService,
)
from app.common.connections.db.supabase_client import (
    create_authenticated_supabase_client,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    get_authenticated_farm_user,
)


def get_weight_record_service(
    context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
) -> WeightRecordService:
    client = create_authenticated_supabase_client(
        context.authenticated_user.access_token
    )
    return WeightRecordService(
        WeightRecordRepository(client),
        AnimalRepository(client),
        AnimalGroupRepository(client),
    )
