from fastapi import APIRouter

from app.FeedAndInventory.FeedType.controllers.feed_type_controller import (
    FeedTypeController,
)
from app.FeedAndInventory.FeedType.dto.feed_type_response_schema import (
    FeedTypeListResponse,
)

router = APIRouter(prefix="/me/feed/types", tags=["feed-inventory"])
feed_type_controller = FeedTypeController()

router.add_api_route(
    "/farms/{farm_id}/species/{species_id}",
    feed_type_controller.list_by_species,
    methods=["GET"],
    response_model=FeedTypeListResponse,
)
