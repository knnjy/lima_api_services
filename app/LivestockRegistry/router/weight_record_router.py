from fastapi import APIRouter, status

from app.LivestockRegistry.controllers.weight_record_controller import (
    WeightRecordController,
)
from app.LivestockRegistry.dto.weight_record_schema import (
    WeightRecordListResponse,
    WeightRecordResponse,
)


router = APIRouter(prefix="/me/weight-records", tags=["weight-records"])
weight_record_controller = WeightRecordController()

router.add_api_route(
    "/create",
    weight_record_controller.create_record,
    methods=["POST"],
    response_model=WeightRecordResponse,
    status_code=status.HTTP_201_CREATED,
)
router.add_api_route(
    "",
    weight_record_controller.list_records,
    methods=["POST"],
    response_model=WeightRecordListResponse,
)
