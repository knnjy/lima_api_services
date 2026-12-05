from fastapi import APIRouter, status

from app.Health.Vaccination.controllers.vaccination_controller import (
    VaccinationController,
)
from app.Health.Vaccination.dto.vaccination_schema import (
    VaccinationRecordListResponse,
    VaccinationRecordResponse,
    VaccinationScheduleListResponse,
    VaccinationScheduleResponse,
    VaccinationScheduleStatusUpdateResponse,
)


router = APIRouter(prefix="/me/health", tags=["vaccination"])
vaccination_controller = VaccinationController()

router.add_api_route(
    "/vaccination-schedules/farms/{farm_id}",
    vaccination_controller.create_schedule,
    methods=["POST"],
    response_model=VaccinationScheduleResponse,
    status_code=status.HTTP_201_CREATED,
)
router.add_api_route(
    "/vaccination-schedules/farms/{farm_id}",
    vaccination_controller.list_schedules,
    methods=["GET"],
    response_model=VaccinationScheduleListResponse,
)
router.add_api_route(
    "/vaccination-schedules/farms/{farm_id}/incoming",
    vaccination_controller.list_incoming_schedules,
    methods=["GET"],
    response_model=VaccinationScheduleListResponse,
)
router.add_api_route(
    "/vaccination-schedules/farms/{farm_id}/{schedule_id}",
    vaccination_controller.get_schedule,
    methods=["GET"],
    response_model=VaccinationScheduleResponse,
)
router.add_api_route(
    "/vaccination-schedules/farms/{farm_id}/{schedule_id}/status",
    vaccination_controller.update_schedule_status,
    methods=["POST"],
    response_model=VaccinationScheduleStatusUpdateResponse,
)
router.add_api_route(
    "/vaccination-records/farms/{farm_id}",
    vaccination_controller.create_record,
    methods=["POST"],
    response_model=VaccinationRecordResponse,
    status_code=status.HTTP_201_CREATED,
)
router.add_api_route(
    "/vaccination-records/farms/{farm_id}",
    vaccination_controller.list_records,
    methods=["GET"],
    response_model=VaccinationRecordListResponse,
)
router.add_api_route(
    "/vaccination-records/farms/{farm_id}/{vaccination_id}",
    vaccination_controller.get_record,
    methods=["GET"],
    response_model=VaccinationRecordResponse,
)
