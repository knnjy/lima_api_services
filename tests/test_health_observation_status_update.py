import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.Authentication.dependencies import AuthenticatedUser
from app.Health.HealthReport.dao.health_observation_repository import (
    HealthObservationRepository,
)
from app.Health.HealthReport.dto.health_observation_schema import (
    HealthObservationResponse,
    HealthObservationStatusUpdate,
)
from app.Health.HealthReport.router.health_observation_router import router
from app.Health.HealthReport.services.health_observation_service import (
    HealthObservationFarmAccessDeniedError,
    HealthObservationService,
)
from app.Health.HealthReport.utils.health_observation_dependencies import (
    get_health_observation_service,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    FarmRoleMembership,
    get_authenticated_farm_user,
)


def observation_row(farm_id, observation_id, status):
    now = datetime.now(timezone.utc).isoformat()
    return {
        "observation_id": str(observation_id),
        "farm_id": str(farm_id),
        "animal_id": str(uuid4()),
        "animal_group_id": None,
        "recorded_by": str(uuid4()),
        "severity": "mild",
        "status": status,
        "resolved_at": None,
        "notes": None,
        "affected_count": 1,
        "symptom_start_date": None,
        "observed_at": now,
        "created_at": now,
        "updated_at": now,
        "deleted_at": None,
    }


class HealthObservationStatusUpdateSchemaTests(unittest.TestCase):
    def test_only_accepts_supported_statuses(self) -> None:
        for status in ("active", "recovering", "resolved", "died"):
            self.assertEqual(
                HealthObservationStatusUpdate(status=status).status,
                status,
            )

        with self.assertRaises(ValidationError):
            HealthObservationStatusUpdate(status="unknown")


class HealthObservationStatusUpdateRepositoryTests(unittest.TestCase):
    def test_updates_status_for_observation_in_farm(self) -> None:
        farm_id = str(uuid4())
        observation_id = str(uuid4())
        row = observation_row(farm_id, observation_id, "recovering")
        query = Mock()
        for method in ("update", "eq", "is_", "select"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(data=[row])
        client = Mock()
        client.table.return_value = query

        result = HealthObservationRepository(client).update_status(
            farm_id,
            observation_id,
            "recovering",
        )

        self.assertEqual(result, row)
        client.table.assert_called_once_with("health_observation")
        query.update.assert_called_once_with({"status": "recovering"})
        self.assertIn(
            unittest.mock.call("farm_id", farm_id),
            query.eq.call_args_list,
        )
        self.assertIn(
            unittest.mock.call("observation_id", observation_id),
            query.eq.call_args_list,
        )
        query.is_.assert_called_once_with("deleted_at", "null")


class HealthObservationStatusUpdateServiceTests(unittest.TestCase):
    def test_rejects_nonmember_before_repository_update(self) -> None:
        repository = Mock(spec=HealthObservationRepository)

        with self.assertRaises(HealthObservationFarmAccessDeniedError):
            HealthObservationService(repository).update_status(
                uuid4(),
                uuid4(),
                HealthObservationStatusUpdate(status="resolved"),
                [],
            )

        repository.update_status.assert_not_called()


class HealthObservationStatusUpdateControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.farm_id = uuid4()
        self.observation_id = uuid4()
        self.context = AuthenticatedFarmUser(
            AuthenticatedUser(SimpleNamespace(id=uuid4()), "access-token"),
            [FarmRoleMembership(str(self.farm_id), "1", str(uuid4()))],
        )
        self.service = Mock(spec=HealthObservationService)
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_authenticated_farm_user] = (
            lambda: self.context
        )
        self.app.dependency_overrides[get_health_observation_service] = (
            lambda: self.service
        )
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()

    def test_patch_updates_status_and_returns_observation(self) -> None:
        row = observation_row(self.farm_id, self.observation_id, "resolved")
        self.service.update_status.return_value = (
            HealthObservationResponse.model_validate(row)
        )

        response = self.client.patch(
            f"/me/health/observations/farms/{self.farm_id}"
            f"/{self.observation_id}/status",
            json={"status": "resolved"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "resolved")
        self.service.update_status.assert_called_once_with(
            self.farm_id,
            self.observation_id,
            HealthObservationStatusUpdate(status="resolved"),
            [str(self.farm_id)],
        )

    def test_patch_rejects_unsupported_status(self) -> None:
        response = self.client.patch(
            f"/me/health/observations/farms/{self.farm_id}"
            f"/{self.observation_id}/status",
            json={"status": "unknown"},
        )

        self.assertEqual(response.status_code, 422)
        self.service.update_status.assert_not_called()
