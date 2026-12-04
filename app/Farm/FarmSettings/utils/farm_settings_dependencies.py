from fastapi import Depends

from app.Farm.FarmInvitations.services.farm_invitation_service import (
    FarmInvitationService,
)
from app.Farm.FarmInvitations.utils.farm_invitation_dependencies import (
    get_farm_invitation_service,
)
from app.Farm.FarmManagement.services.farm_service import FarmService
from app.Farm.FarmManagement.utils.farm_dependencies import get_farm_service
from app.Farm.FarmMemberships.services.farm_membership_service import (
    FarmMembershipService,
)
from app.Farm.FarmMemberships.utils.membership_dependencies import (
    get_farm_membership_service,
)
from app.Farm.FarmSettings.services.farm_settings_service import (
    FarmSettingsService,
)


def get_farm_settings_service(
    farm_service: FarmService = Depends(get_farm_service),
    membership_service: FarmMembershipService = Depends(
        get_farm_membership_service
    ),
    invitation_service: FarmInvitationService = Depends(
        get_farm_invitation_service
    ),
) -> FarmSettingsService:
    return FarmSettingsService(
        farm_service,
        membership_service,
        invitation_service,
    )
