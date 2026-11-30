from fastapi import APIRouter

from app.Health.HealthReport.controllers.health_observation_controller import (
    HealthObservationController,
)
from app.Health.HealthReport.dto.health_observation_schema import (
    HealthObservationListResponse,
)


router = APIRouter(prefix="/me/health/observations", tags=["health"])
health_observation_controller = HealthObservationController()

router.add_api_route(
    "/farms/{farm_id}/species/{species_id}",
    health_observation_controller.list_by_farm_and_species,
    methods=["GET"],
    response_model=HealthObservationListResponse,
)
