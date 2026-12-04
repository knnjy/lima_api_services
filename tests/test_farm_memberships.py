import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID, uuid4

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.Authentication.dependencies import AuthenticatedUser, get_authenticated_user
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    FarmRoleMembership,
    get_authenticated_farm_user,
)
from app.Farm.FarmMemberships.router.farm_membership_router import (
    farm_memberships_router,
    router,
)

from app.Farm.FarmMemberships.dao.farm_membership_repository import (
    FarmMembershipDataAccessError,
    FarmMembershipRepository,
)
from app.Farm.FarmInvitations.utils.farm_invitation_dependencies import (
    get_farm_invitation_service,
)
from app.Farm.FarmMemberships.utils.membership_dependencies import (
    get_farm_membership_service,
)
from app.Farm.FarmMemberships.services.farm_membership_service import (
    FarmNotFoundError,
    FarmMembershipService,
    FarmMembershipUnavailableError,
)
from app.Farm.FarmMemberships.dto.farm_membership_schema import (
    FarmMembershipCreate,
    MembershipResponse,
)


class FarmMembershipRepositoryTests(unittest.TestCase):
    def test_get_active_memberships_filters_user_and_orders_by_joined_at(self) -> None:
        memberships = [{"farm_id": "farm-1", "status": "active"}]
        query = Mock()
        query.select.return_value = query
        query.eq.return_value = query
        query.order.return_value = query
        query.execute.return_value = SimpleNamespace(data=memberships)
        client = Mock()
        client.table.return_value = query

        result = FarmMembershipRepository(client).get_active_memberships("user-123")

        self.assertEqual(result, memberships)
        client.table.assert_called_once_with("farm_membership")
        query.select.assert_called_once_with("*")
        self.assertEqual(
            query.eq.call_args_list,
            [
                unittest.mock.call("user_id", "user-123"),
                unittest.mock.call("status", "active"),
            ],
        )
        query.order.assert_called_once_with("joined_at")
        query.execute.assert_called_once_with()

    def test_get_profiles_by_user_ids_selects_member_details(self) -> None:
        profiles = [{"user_id": "user-123", "first_name": "Alex"}]
        query = Mock()
        query.select.return_value = query
        query.in_.return_value = query
        query.execute.return_value = SimpleNamespace(data=profiles)
        client = Mock()
        client.table.return_value = query

        result = FarmMembershipRepository(client).get_profiles_by_user_ids(
            ["user-123"]
        )

        self.assertEqual(result, profiles)
        client.table.assert_called_once_with("profile")
        query.select.assert_called_once_with(
            "user_id,first_name,middle_name,last_name,suffix"
        )
        query.in_.assert_called_once_with("user_id", ["user-123"])

    def test_database_failure_is_reported(self) -> None:
        query = Mock()
        query.select.return_value = query
        query.eq.return_value = query
        query.order.return_value = query
        query.execute.side_effect = httpx.ConnectError("database unavailable")
        client = Mock()
        client.table.return_value = query

        with self.assertRaises(FarmMembershipDataAccessError):
            FarmMembershipRepository(client).get_active_memberships("user-123")

    def test_create_membership_requests_inserted_row(self) -> None:
        membership = {"user_id": "user-123", "farm_id": "farm-123", "role_id": 1}
        query = Mock()
        query.insert.return_value = query
        query.select.return_value = query
        query.execute.return_value = SimpleNamespace(data=[membership])
        client = Mock()
        client.table.return_value = query

        result = FarmMembershipRepository(client).create_membership(
            FarmMembershipCreate(
                user_id=UUID("00000000-0000-0000-0000-000000000123"),
                farm_id=UUID("00000000-0000-0000-0000-000000000456"),
                role_id=1,
            )
        )

        self.assertEqual(result, membership)
        client.table.assert_called_once_with("farm_membership")
        query.select.assert_called_once_with("*")

    def test_farm_exists_checks_farm_foreign_key(self) -> None:
        query = Mock()
        query.select.return_value = query
        query.eq.return_value = query
        query.limit.return_value = query
        query.execute.return_value = SimpleNamespace(data=[{"farm_id": "farm-123"}])
        client = Mock()
        client.table.return_value = query

        exists = FarmMembershipRepository(client).farm_exists("farm-123")

        self.assertTrue(exists)
        client.table.assert_called_once_with("farm")
        query.select.assert_called_once_with("farm_id")
        query.eq.assert_called_once_with("farm_id", "farm-123")
        query.limit.assert_called_once_with(1)


class FarmMembershipServiceTests(unittest.TestCase):
    def test_get_active_memberships_delegates_to_repository(self) -> None:
        memberships = [{"farm_id": "farm-1", "status": "active"}]
        repository = Mock(spec=FarmMembershipRepository)
        repository.get_active_memberships.return_value = memberships

        result = FarmMembershipService(repository).get_active_memberships("user-123")

        self.assertEqual(result, memberships)
        repository.get_active_memberships.assert_called_once_with("user-123")

    def test_list_current_members_by_farm_enriches_active_members(self) -> None:
        membership_id = uuid4()
        repository = Mock(spec=FarmMembershipRepository)
        repository.list_by_farm.return_value = [
            {
                "id": str(membership_id),
                "user_id": "user-123",
                "role_id": 2,
                "status": "active",
            },
            {
                "user_id": "user-removed",
                "role_id": 2,
                "status": "removed",
            },
        ]
        repository.get_profiles_by_user_ids.return_value = [
            {
                "user_id": "user-123",
                "first_name": "Alex",
                "last_name": "Rivera",
            },
        ]

        result = FarmMembershipService(repository).list_current_members_by_farm(
            "farm-123"
        )

        self.assertEqual(
            result,
            [
                MembershipResponse(
                    membership_id=membership_id,
                    email=None,
                    member_name="Alex Rivera",
                    role_id=2,
                    role_name="Worker",
                )
            ],
        )
        repository.get_profiles_by_user_ids.assert_called_once_with(
            ["user-123"]
        )

    def test_repository_failure_is_reported_as_unavailable(self) -> None:
        repository = Mock(spec=FarmMembershipRepository)
        repository.get_active_memberships.side_effect = FarmMembershipDataAccessError

        with self.assertRaises(FarmMembershipUnavailableError):
            FarmMembershipService(repository).get_active_memberships("user-123")

    def test_create_membership_checks_farm_before_insert(self) -> None:
        member_data = FarmMembershipCreate(
            user_id=uuid4(),
            farm_id=uuid4(),
            role_id=1,
        )
        created = {"id": str(uuid4())}
        repository = Mock(spec=FarmMembershipRepository)
        repository.farm_exists.return_value = True
        repository.create_membership.return_value = created

        result = FarmMembershipService(repository).create_membership(member_data)

        self.assertEqual(result, created)
        repository.farm_exists.assert_called_once_with(str(member_data.farm_id))
        repository.create_membership.assert_called_once_with(member_data)

    def test_create_membership_does_not_insert_when_farm_is_missing(self) -> None:
        member_data = FarmMembershipCreate(
            user_id=uuid4(),
            farm_id=uuid4(),
            role_id=1,
        )
        repository = Mock(spec=FarmMembershipRepository)
        repository.farm_exists.return_value = False

        with self.assertRaises(FarmNotFoundError):
            FarmMembershipService(repository).create_membership(member_data)

        repository.create_membership.assert_not_called()


class FarmMembershipControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        app = FastAPI()
        app.include_router(router)
        app.include_router(farm_memberships_router)
        self.client = TestClient(app)
        self.authenticated_user = AuthenticatedUser(
            SimpleNamespace(id="user-123"),
            "access-token",
        )
        app.dependency_overrides[get_authenticated_user] = (
            lambda: self.authenticated_user
        )

    def tearDown(self) -> None:
        self.client.app.dependency_overrides.clear()

    def test_get_my_farms_returns_active_memberships_for_authenticated_user(self) -> None:
        memberships = [{"farm_id": "farm-1", "status": "active"}]
        service = Mock(spec=FarmMembershipService)
        service.get_active_memberships.return_value = memberships
        self.client.app.dependency_overrides[get_farm_membership_service] = (
            lambda: service
        )

        response = self.client.get("/me/farms")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), memberships)
        service.get_active_memberships.assert_called_once_with("user-123")

    def test_database_failure_returns_503(self) -> None:
        service = Mock(spec=FarmMembershipService)
        service.get_active_memberships.side_effect = FarmMembershipUnavailableError
        self.client.app.dependency_overrides[get_farm_membership_service] = (
            lambda: service
        )

        response = self.client.get("/me/farms")

        self.assertEqual(response.status_code, 503)

    def test_list_farm_memberships_returns_members_and_pending_invitations(self) -> None:
        farm_id = uuid4()
        membership_id = uuid4()
        invitation_id = uuid4()
        membership_service = Mock(spec=FarmMembershipService)
        membership_service.list_current_members_by_farm.return_value = [
            MembershipResponse(
                membership_id=membership_id,
                email=None,
                member_name="Alex Rivera",
                role_id=2,
                role_name="Worker",
            )
        ]
        invitation_service = Mock()
        invitation_service.list_invitations.return_value = [
            SimpleNamespace(
                invitation_id=invitation_id,
                email="invitee@example.com",
                phone=None,
                status="pending",
                role_id=2,
            ),
            SimpleNamespace(
                invitation_id=uuid4(),
                email="accepted@example.com",
                phone=None,
                status="accepted",
                role_id=2,
            ),
        ]
        self.client.app.dependency_overrides[get_authenticated_farm_user] = (
            lambda: AuthenticatedFarmUser(
                self.authenticated_user,
                [FarmRoleMembership(str(farm_id), "1")],
            )
        )
        self.client.app.dependency_overrides[get_farm_membership_service] = (
            lambda: membership_service
        )
        self.client.app.dependency_overrides[get_farm_invitation_service] = (
            lambda: invitation_service
        )

        response = self.client.get(f"/me/farms/{farm_id}/memberships")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "memberships": [
                    {
                        "membership_id": str(membership_id),
                        "email": None,
                        "phone": None,
                        "member_name": "Alex Rivera",
                        "role_id": 2,
                        "role_name": "Worker",
                    }
                ],
                "total_count": 1,
                "pending_invitations": [
                    {
                        "invitation_id": str(invitation_id),
                        "email": "invitee@example.com",
                        "phone": None,
                        "member_name": None,
                        "role_id": 2,
                        "role_name": "Worker",
                    }
                ],
            },
        )
        membership_service.list_current_members_by_farm.assert_called_once_with(
            str(farm_id)
        )
        invitation_service.list_invitations.assert_called_once_with(farm_id)

    def test_list_farm_memberships_rejects_non_owner(self) -> None:
        farm_id = uuid4()
        membership_service = Mock(spec=FarmMembershipService)
        invitation_service = Mock()
        self.client.app.dependency_overrides[get_authenticated_farm_user] = (
            lambda: AuthenticatedFarmUser(
                self.authenticated_user,
                [FarmRoleMembership(str(farm_id), "2")],
            )
        )
        self.client.app.dependency_overrides[get_farm_membership_service] = (
            lambda: membership_service
        )
        self.client.app.dependency_overrides[get_farm_invitation_service] = (
            lambda: invitation_service
        )

        response = self.client.get(f"/me/farms/{farm_id}/memberships")

        self.assertEqual(response.status_code, 403)
        membership_service.list_current_members_by_farm.assert_not_called()
        invitation_service.list_invitations.assert_not_called()

    def test_create_membership_uses_authenticated_user_and_returns_created_row(self) -> None:
        user_id = uuid4()
        farm_id = uuid4()
        self.authenticated_user.user = SimpleNamespace(id=user_id)
        membership = {
            "id": str(uuid4()),
            "user_id": str(user_id),
            "farm_id": str(farm_id),
            "role_id": 1,
            "invitation_id": None,
            "status": "active",
            "joined_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-01T00:00:00Z",
        }
        service = Mock(spec=FarmMembershipService)
        service.create_membership.return_value = membership
        self.client.app.dependency_overrides[get_farm_membership_service] = (
            lambda: service
        )

        response = self.client.post(
            "/me/farms",
            json={"farm_id": str(farm_id), "role_id": 1},
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), membership)
        service.create_membership.assert_called_once_with(
            FarmMembershipCreate(
                user_id=user_id,
                farm_id=farm_id,
                role_id=1,
            )
        )

    def test_create_membership_returns_404_for_missing_farm(self) -> None:
        self.authenticated_user.user = SimpleNamespace(id=uuid4())
        service = Mock(spec=FarmMembershipService)
        service.create_membership.side_effect = FarmNotFoundError
        self.client.app.dependency_overrides[get_farm_membership_service] = (
            lambda: service
        )

        response = self.client.post(
            "/me/farms",
            json={"farm_id": str(uuid4()), "role_id": 1},
        )

        self.assertEqual(response.status_code, 404)


class AuthenticatedFarmUserDependencyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.authenticated_user = AuthenticatedUser(
            SimpleNamespace(id="user-123"),
            "access-token",
        )

    def test_builds_typed_farm_role_memberships(self) -> None:
        service = Mock(spec=FarmMembershipService)
        service.get_active_memberships.return_value = [
            {"farm_id": "farm-1", "role_id": "role-1"},
            {"farm_id": "farm-2", "role_id": "role-2"},
        ]

        result = get_authenticated_farm_user(self.authenticated_user, service)

        self.assertEqual(
            result,
            AuthenticatedFarmUser(
                self.authenticated_user,
                [
                    FarmRoleMembership("farm-1", "role-1"),
                    FarmRoleMembership("farm-2", "role-2"),
                ],
            ),
        )
        service.get_active_memberships.assert_called_once_with("user-123")

    def test_unavailable_membership_service_returns_503(self) -> None:
        service = Mock(spec=FarmMembershipService)
        service.get_active_memberships.side_effect = FarmMembershipUnavailableError

        with self.assertRaises(HTTPException) as raised:
            get_authenticated_farm_user(self.authenticated_user, service)

        self.assertEqual(raised.exception.status_code, 503)
