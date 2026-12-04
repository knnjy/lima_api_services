from fastapi import APIRouter, status

from app.Health.Treatment.controllers.treatment_controller import (
    TreatmentController,
)
from app.Health.Treatment.dto.treatment_schema import (
    TreatmentLogListResponse,
    TreatmentLogResponse,
    TreatmentScheduleListResponse,
    TreatmentScheduleResponse,
    TreatmentScheduleStatusUpdateResponse,
)


router = APIRouter(prefix="/me/health", tags=["treatment"])
treatment_controller = TreatmentController()

router.add_api_route(
    "/treatment-schedules/farms/{farm_id}",
    treatment_controller.create_schedule,
    methods=["POST"],
    response_model=TreatmentScheduleResponse,
    status_code=status.HTTP_201_CREATED,
)
router.add_api_route(
    "/treatment-schedules/farms/{farm_id}",
    treatment_controller.list_schedules,
    methods=["GET"],
    response_model=TreatmentScheduleListResponse,
)
router.add_api_route(
    "/treatment-schedules/farms/{farm_id}/{treatment_schedule_id}",
    treatment_controller.get_schedule,
    methods=["GET"],
    response_model=TreatmentScheduleResponse,
)
router.add_api_route(
    "/treatment-schedules/farms/{farm_id}/{treatment_schedule_id}/status",
    treatment_controller.update_schedule_status,
    methods=["POST"],
    response_model=TreatmentScheduleStatusUpdateResponse,
)

router.add_api_route(
    "/treatments/farms/{farm_id}",
    treatment_controller.list_logs,
    methods=["GET"],
    response_model=TreatmentLogListResponse,
)
router.add_api_route(
    "/treatments/farms/{farm_id}/{treatment_id}",
    treatment_controller.get_log,
    methods=["GET"],
    response_model=TreatmentLogResponse,
)
