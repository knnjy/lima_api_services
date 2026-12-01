import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.Authentication.dependencies import AuthenticatedUser
from app.Health.HealthReport.dao.health_observation_repository import (
    HealthObservationRepository,
)
from app.Health.HealthReport.dto.health_observation_schema import (
    HealthObservationListResponse,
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
from app.common.dto.page_meta_dto import PageMeta


class HealthObservationRepositoryTests(unittest.TestCase):
    def test_list_by_farm_and_species_filters_both_target_types(self) -> None:
        farm_id = str(uuid4())
        query = Mock()
        for method in ("select", "eq", "or_", "is_", "order", "range"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(data=[], count=3)
        client = Mock()
        client.table.return_value = query

        result = HealthObservationRepository(client).list_by_farm_and_species(
            farm_id,
            2,
            2,
            5,
        )

        self.assertEqual(result, ([], 3))
        client.table.assert_called_once_with("health_observation")
        self.assertIn(
            unittest.mock.call("farm_id", farm_id),
            query.eq.call_args_list,
        )
        self.assertIn(
            unittest.mock.call("animal.species_id", 2),
            query.eq.call_args_list,
        )
        self.assertIn(
            unittest.mock.call("animal_group.species_id", 2),
            query.eq.call_args_list,
        )
        query.or_.assert_called_once_with(
            "animal.not.is.null,animal_group.not.is.null"
        )
        query.is_.assert_called_once_with("deleted_at", "null")
        query.range.assert_called_once_with(5, 9)


class HealthObservationServiceTests(unittest.TestCase):
    def test_list_returns_observations_with_page_meta(self) -> None:
        farm_id = uuid4()
        observation_id = uuid4()
        now = datetime.now(timezone.utc)
        repository = Mock(spec=HealthObservationRepository)
        repository.list_by_farm_and_species.return_value = (
            [
                {
                    "observation_id": str(observation_id),
                    "farm_id": str(farm_id),
                    "animal_id": str(uuid4()),
                    "animal_group_id": None,
                    "recorded_by": str(uuid4()),
                    "severity": "moderate",
                    "status": "active",
                    "resolved_at": None,
                    "notes": None,
                    "affected_count": 1,
                    "symptom_start_date": None,
                    "observed_at": now.isoformat(),
                    "created_at": now.isoformat(),
                    "updated_at": now.isoformat(),
                    "deleted_at": None,
                    "animal": {"species_id": 2},
                    "animal_group": None,
                }
            ],
            12,
        )

        result = HealthObservationService(repository).list_by_farm_and_species(
            farm_id,
            2,
            [str(farm_id)],
            2,
            5,
        )

        self.assertEqual(result.data[0].observation_id, observation_id)
        self.assertEqual(
            result.meta,
            PageMeta(page=2, page_size=5, total=12, total_pages=3),
        )

    def test_list_rejects_farm_without_membership(self) -> None:
        repository = Mock(spec=HealthObservationRepository)

        with self.assertRaises(HealthObservationFarmAccessDeniedError):
            HealthObservationService(repository).list_by_farm_and_species(
                uuid4(),
                2,
                [],
                1,
                10,
            )

        repository.list_by_farm_and_species.assert_not_called()


class HealthObservationControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.farm_id = uuid4()
        self.species_id = 2
        self.context = AuthenticatedFarmUser(
            AuthenticatedUser(SimpleNamespace(id=uuid4()), "access-token"),
            [FarmRoleMembership(str(self.farm_id), "1")],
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

    def test_list_by_farm_and_species_returns_paginated_observations(self) -> None:
        self.service.list_by_farm_and_species.return_value = (
            HealthObservationListResponse(
                data=[],
                meta=PageMeta(page=2, page_size=5, total=12, total_pages=3),
            )
        )

        response = self.client.get(
            f"/me/health/observations/farms/{self.farm_id}/species/"
            f"{self.species_id}?page=2&page_size=5"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], [])
        self.assertEqual(response.json()["meta"]["total_pages"], 3)
        self.service.list_by_farm_and_species.assert_called_once_with(
            self.farm_id,
            self.species_id,
            [str(self.farm_id)],
            2,
            5,
        )
