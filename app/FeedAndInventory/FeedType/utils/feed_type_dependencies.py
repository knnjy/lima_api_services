from fastapi import Depends

from app.FeedAndInventory.FeedType.dao.feed_type_repository import FeedTypeRepository
from app.FeedAndInventory.FeedType.services.feed_type_service import FeedTypeService
from app.common.connections.db.supabase_client import (
    create_authenticated_supabase_client,
)
from app.common.dao.species_name_repository import SpeciesNameRepository
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    get_authenticated_farm_user,
)


def get_feed_type_service(
    context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
) -> FeedTypeService:
    client = create_authenticated_supabase_client(
        context.authenticated_user.access_token
    )
    return FeedTypeService(
        FeedTypeRepository(client),
        SpeciesNameRepository(client),
    )
