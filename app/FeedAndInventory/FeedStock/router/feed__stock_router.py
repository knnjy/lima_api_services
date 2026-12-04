from fastapi import APIRouter

from app.FeedAndInventory.FeedStock.controllers.feed_stock_controller import (
    FeedStockController,
)
from app.FeedAndInventory.FeedStock.dto.feed_stock_schema import (
    FeedStockBalanceList,
)

router = APIRouter(prefix="/me/feed/stock", tags=["feed-inventory"])
feed_stock_controller = FeedStockController()

router.add_api_route(
    "/farms/{farm_id}/feed-stock",
    feed_stock_controller.list_feed_stock,
    methods=["GET"],
    response_model=FeedStockBalanceList,
)
