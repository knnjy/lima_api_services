
from pydantic import BaseModel

from app.Farm.FarmInvitations.dto.farm_invitation_schema import CreatedInvitationResponse
from app.Farm.FarmManagement.dto.farm_schema import FarmResponse
from app.Farm.FarmMemberships.dto.farm_membership_schema import (
    FarmMembershipResponse,
)


class FarmGeneralSettings(BaseModel):
    farm_data: FarmResponse
    members: list[FarmMembershipResponse]
    invitation: list[CreatedInvitationResponse]