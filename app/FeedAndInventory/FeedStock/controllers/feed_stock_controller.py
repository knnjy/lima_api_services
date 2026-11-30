from uuid import UUID

from fastapi import Depends, HTTPException, Query, status

from app.FeedAndInventory.FeedStock.dto.feed_stock_schema import (
    FeedStockBalanceList,
)
from app.FeedAndInventory.FeedStock.services.feed_stock_service import (
    FeedStockFarmAccessDeniedError,
    FeedStockService,
    FeedStockUnavailableError,
)
from app.FeedAndInventory.FeedStock.utils.feed_stock_dependencies import (
    get_feed_stock_service,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    get_authenticated_farm_user,
)


class FeedStockController:
    def list_feed_stock(
        self,
        farm_id: UUID,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=10, ge=1, le=50),
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        feed_stock_service: FeedStockService = Depends(get_feed_stock_service),
    ) -> FeedStockBalanceList:
        try:
            return feed_stock_service.list_feed_stock(
                farm_id,
                [membership.farm_id for membership in context.memberships],
                page,
                page_size,
            )
        except FeedStockFarmAccessDeniedError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this farm",
            ) from exc
        except FeedStockUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Feed-stock service is unavailable",
            ) from exc
