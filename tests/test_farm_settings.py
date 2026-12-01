import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.Authentication.dependencies import AuthenticatedUser
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    FarmRoleMembership,
    get_authenticated_farm_user,
)
from app.Farm.FarmInvitations.services.farm_invitation_service import (
    FarmInvitationService,
)
from app.Farm.FarmManagement.dto.farm_schema import FarmResponse
from app.Farm.FarmManagement.services.farm_service import FarmService
from app.Farm.FarmMemberships.services.farm_membership_service import (
    FarmMembershipService,
)
from app.Farm.FarmSettings.services.farm_settings_service import (
    FarmSettingsAccessDeniedError,
    FarmSettingsService,
)
from app.Farm.FarmSettings.dto.farm_settings_schema import FarmGeneralSettings
from app.Farm.FarmSettings.router.farm_settings_router import router
from app.Farm.FarmSettings.utils.farm_settings_dependencies import (
    get_farm_settings_service,
)
from app.LivestockRegistry.errors import FarmNotFoundError


class FarmSettingsServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.farm_id = uuid4()
        self.user_id = uuid4()
        self.farm_service = Mock(spec=FarmService)
        self.membership_service = Mock(spec=FarmMembershipService)
        self.invitation_service = Mock(spec=FarmInvitationService)
        self.service = FarmSettingsService(
            self.farm_service,
            self.membership_service,
            self.invitation_service,
        )
        timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.farm_service.get_farm.return_value = FarmResponse(
            farm_id=self.farm_id,
            farm_name="Green Farm",
            created_by=self.user_id,
            province="Province",
            city_municipality="Municipality",
            address_line=None,
            is_active=True,
            created_at=timestamp,
            updated_at=timestamp,
        )
        self.membership_service.list_by_farm.return_value = [
            {
                "id": str(uuid4()),
                "user_id": str(self.user_id),
                "farm_id": str(self.farm_id),
                "role_id": 1,
                "invitation_id": None,
                "status": "active",
                "joined_at": timestamp.isoformat(),
                "updated_at": timestamp.isoformat(),
            }
        ]
        self.invitation_service.list_invitations.return_value = []

    def test_owner_gets_aggregated_general_settings(self) -> None:
        result = self.service.get_general_settings(
            self.farm_id,
            [str(self.farm_id)],
            [str(self.farm_id)],
        )

        self.assertEqual(result.farm_data.farm_id, self.farm_id)
        self.assertEqual(len(result.members), 1)
        self.assertEqual(result.members[0].role_id, 1)
        self.assertEqual(result.invitation, [])
        self.farm_service.get_farm.assert_called_once()
        self.membership_service.list_by_farm.assert_called_once_with(
            str(self.farm_id)
        )
        self.invitation_service.list_invitations.assert_called_once_with(
            self.farm_id
        )

    def test_non_owner_cannot_read_general_settings(self) -> None:
        with self.assertRaises(FarmSettingsAccessDeniedError):
            self.service.get_general_settings(
                self.farm_id,
                [str(self.farm_id)],
                [],
            )

        self.farm_service.get_farm.assert_not_called()
        self.membership_service.list_by_farm.assert_not_called()
        self.invitation_service.list_invitations.assert_not_called()

    def test_non_member_gets_not_found(self) -> None:
        with self.assertRaises(FarmNotFoundError):
            self.service.get_general_settings(self.farm_id, [], [])

        self.farm_service.get_farm.assert_not_called()


class FarmSettingsControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.farm_id = uuid4()
        self.user_id = uuid4()
        self.membership_id = uuid4()
        timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
        settings = FarmGeneralSettings(
            farm_data=FarmResponse(
                farm_id=self.farm_id,
                farm_name="Green Farm",
                created_by=self.user_id,
                province="Province",
                city_municipality="Municipality",
                address_line=None,
                is_active=True,
                created_at=timestamp,
                updated_at=timestamp,
            ),
            members=[
                {
                    "id": self.membership_id,
                    "user_id": self.user_id,
                    "farm_id": self.farm_id,
                    "role_id": 1,
                    "invitation_id": None,
                    "status": "active",
                    "joined_at": timestamp,
                    "updated_at": timestamp,
                }
            ],
            invitation=[],
        )
        self.settings_service = Mock(spec=FarmSettingsService)
        self.settings_service.get_general_settings.return_value = settings
        self.context = AuthenticatedFarmUser(
            AuthenticatedUser(
                SimpleNamespace(id=self.user_id),
                "access-token",
            ),
            [
                FarmRoleMembership(
                    str(self.farm_id),
                    "1",
                    str(self.membership_id),
                )
            ],
        )
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_authenticated_farm_user] = (
            lambda: self.context
        )
        self.app.dependency_overrides[get_farm_settings_service] = (
            lambda: self.settings_service
        )
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()

    def test_get_general_settings_by_farm_id(self) -> None:
        response = self.client.get(
            f"/farms/{self.farm_id}/settings/general"
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["farm_data"]["farm_id"], str(self.farm_id))
        self.assertEqual(len(body["members"]), 1)
        self.assertEqual(body["members"][0]["role_id"], 1)
        self.assertEqual(body["invitation"], [])
        self.settings_service.get_general_settings.assert_called_once_with(
            self.farm_id,
            [str(self.farm_id)],
            [str(self.farm_id)],
        )


if __name__ == "__main__":
    unittest.main()
