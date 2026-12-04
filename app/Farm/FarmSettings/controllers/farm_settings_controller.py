from uuid import UUID

from fastapi import Depends, HTTPException, status

from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    get_authenticated_farm_user,
)
from app.Farm.FarmSettings.dto.farm_settings_schema import FarmGeneralSettings
from app.Farm.FarmSettings.services.farm_settings_service import (
    FarmSettingsAccessDeniedError,
    FarmSettingsService,
    FarmSettingsUnavailableError,
)
from app.Farm.FarmSettings.utils.farm_settings_dependencies import (
    get_farm_settings_service,
)
from app.LivestockRegistry.errors import FarmNotFoundError


class FarmSettingsController:
    def get_general_settings(
        self,
        farm_id: UUID,
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        farm_settings_service: FarmSettingsService = Depends(
            get_farm_settings_service
        ),
    ) -> FarmGeneralSettings:
        farm_ids = [
            membership.farm_id for membership in context.memberships
        ]
        owner_farm_ids = [
            membership.farm_id
            for membership in context.memberships
            if membership.role_id == "1"
        ]
        try:
            return farm_settings_service.get_general_settings(
                farm_id,
                farm_ids,
                owner_farm_ids,
            )
        except FarmNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Farm not found",
            ) from exc
        except FarmSettingsAccessDeniedError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only farm owners can view general settings",
            ) from exc
        except FarmSettingsUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Farm settings service is unavailable",
            ) from exc
