from fastapi import APIRouter

from app.Farm.FarmSettings.controllers.farm_settings_controller import (
    FarmSettingsController,
)
from app.Farm.FarmSettings.dto.farm_settings_schema import FarmGeneralSettings


router = APIRouter(
    prefix="/farms/{farm_id}/settings",
    tags=["farm-settings"],
)
controller = FarmSettingsController()

router.add_api_route(
    "/general",
    controller.get_general_settings,
    methods=["GET"],
    response_model=FarmGeneralSettings,
)
