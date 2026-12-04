from fastapi import Depends

from app.FeedAndInventory.FeedStock.dao.feed_stock_repository import (
    FeedStockRepository,
)
from app.FeedAndInventory.FeedStock.services.feed_stock_service import (
    FeedStockService,
)
from app.common.connections.db.supabase_client import (
    create_authenticated_supabase_client,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    get_authenticated_farm_user,
)


def get_feed_stock_service(
    context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
) -> FeedStockService:
    client = create_authenticated_supabase_client(
        context.authenticated_user.access_token
    )
    return FeedStockService(FeedStockRepository(client))
