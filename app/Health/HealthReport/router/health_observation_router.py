from fastapi import APIRouter, status

from app.Health.HealthReport.controllers.health_observation_controller import (
    HealthObservationController,
)
from app.Health.HealthReport.dto.health_observation_schema import (
    HealthObservationResponse,
    HealthObservationDetailResponse,
    HealthObservationListResponse,
)


router = APIRouter(prefix="/me/health/observations", tags=["health"])
health_observation_controller = HealthObservationController()

router.add_api_route(
    "/farms/{farm_id}",
    health_observation_controller.create_observation,
    methods=["POST"],
    response_model=HealthObservationResponse,
    status_code=status.HTTP_201_CREATED,
)
router.add_api_route(
    "/farms/{farm_id}",
    health_observation_controller.list_by_farm,
    methods=["GET"],
    response_model=HealthObservationListResponse,
)
router.add_api_route(
    "/farms/{farm_id}/{observation_id}",
    health_observation_controller.get_detail,
    methods=["GET"],
    response_model=HealthObservationDetailResponse,
)
router.add_api_route(
    "/farms/{farm_id}/{observation_id}/status",
    health_observation_controller.update_status,
    methods=["PATCH"],
    response_model=HealthObservationResponse,
)
