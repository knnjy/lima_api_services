from uuid import UUID

from app.Farm.FarmInvitations.services.farm_invitation_service import (
    FarmInvitationService,
    FarmInvitationUnavailableError,
)
from app.Farm.FarmManagement.services.farm_service import (
    FarmService,
    FarmUnavailableError,
)
from app.Farm.FarmMemberships.dto.farm_membership_schema import (
    FarmMembershipResponse,
)
from app.Farm.FarmMemberships.services.farm_membership_service import (
    FarmMembershipService,
    FarmMembershipUnavailableError,
)
from app.Farm.FarmSettings.dto.farm_settings_schema import FarmGeneralSettings
from app.LivestockRegistry.errors import FarmNotFoundError


class FarmSettingsAccessDeniedError(Exception):
    pass


class FarmSettingsUnavailableError(Exception):
    pass


class FarmSettingsService:
    def __init__(
        self,
        farm_service: FarmService,
        membership_service: FarmMembershipService,
        invitation_service: FarmInvitationService,
    ) -> None:
        self._farm_service = farm_service
        self._membership_service = membership_service
        self._invitation_service = invitation_service

    def get_general_settings(
        self,
        farm_id: UUID,
        farm_ids: list[str],
        owner_farm_ids: list[str],
    ) -> FarmGeneralSettings:
        farm_id_text = str(farm_id)
        if farm_id_text not in farm_ids:
            raise FarmNotFoundError
        if farm_id_text not in owner_farm_ids:
            raise FarmSettingsAccessDeniedError

        try:
            farm_data = self._farm_service.get_farm(farm_id, farm_ids)
            member_rows = self._membership_service.list_by_farm(farm_id_text)
            invitations = self._invitation_service.list_invitations(farm_id)
        except FarmNotFoundError:
            raise
        except (
            FarmUnavailableError,
            FarmMembershipUnavailableError,
            FarmInvitationUnavailableError,
        ) as exc:
            raise FarmSettingsUnavailableError from exc

        try:
            members = [
                FarmMembershipResponse.model_validate(row)
                for row in member_rows
            ]
        except (KeyError, ValueError) as exc:
            raise FarmSettingsUnavailableError(
                "Farm membership returned invalid data"
            ) from exc

        return FarmGeneralSettings(
            farm_data=farm_data,
            members=members,
            invitation=invitations,
        )
