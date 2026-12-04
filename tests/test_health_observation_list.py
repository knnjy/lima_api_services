import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from postgrest.exceptions import APIError

from app.Authentication.dependencies import AuthenticatedUser
from app.Health.HealthReport.dao.health_observation_repository import (
    HealthObservationPermissionError,
    HealthObservationRepository,
)
from app.Health.HealthReport.dto.health_observation_schema import (
    HealthObservationCreate,
    HealthObservationDetailResponse,
    HealthObservationListResponse,
    HealthObservationResponse,
    HealthObservationSymptomCreate,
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
    def test_get_detail_includes_animal_group_and_symptom_names(self) -> None:
        farm_id = str(uuid4())
        observation_id = str(uuid4())
        symptom_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        observation = {
            "observation_id": observation_id,
            "farm_id": farm_id,
            "animal_id": str(uuid4()),
            "animal_group_id": None,
            "recorded_by": str(uuid4()),
            "severity": "moderate",
            "status": "active",
            "resolved_at": None,
            "notes": "Reduced appetite",
            "affected_count": 1,
            "symptom_start_date": None,
            "observed_at": now,
            "created_at": now,
            "updated_at": now,
            "deleted_at": None,
            "animal": {
                "name": "Bessie",
                "identifier_number": "COW-12",
            },
            "animal_group": None,
        }
        observation_query = Mock()
        for method in ("select", "eq", "is_", "limit"):
            getattr(observation_query, method).return_value = observation_query
        observation_query.execute.return_value = SimpleNamespace(
            data=[observation]
        )
        symptom_query = Mock()
        for method in ("select", "eq", "is_"):
            getattr(symptom_query, method).return_value = symptom_query
        symptom_query.execute.return_value = SimpleNamespace(
            data=[
                {
                    "symptom_id": symptom_id,
                    "notes": "Observed at feeding",
                    "symptom": {
                        "name": "Reduced appetite",
                        "name_english": "Loss of appetite",
                        "name_filipino": "Walang gana",
                    },
                }
            ]
        )
        membership_query = Mock()
        for method in ("select", "eq", "limit"):
            getattr(membership_query, method).return_value = membership_query
        membership_query.execute.return_value = SimpleNamespace(
            data=[{"user_id": str(uuid4())}]
        )
        profile_query = Mock()
        for method in ("select", "eq", "limit"):
            getattr(profile_query, method).return_value = profile_query
        profile_query.execute.return_value = SimpleNamespace(
            data=[
                {
                    "first_name": "Alex",
                    "middle_name": "M.",
                    "last_name": "Farmer",
                    "suffix": "Jr.",
                }
            ]
        )
        client = Mock()
        client.table.side_effect = [
            observation_query,
            symptom_query,
            membership_query,
            profile_query,
        ]

        result = HealthObservationRepository(client).get_detail_by_id(
            farm_id,
            observation_id,
        )

        self.assertEqual(result["animal_name"], "Bessie")
        self.assertEqual(result["animal_identifier_number"], "COW-12")
        self.assertEqual(result["recorded_by_name"], "Alex M. Farmer Jr.")
        self.assertEqual(
            result["symptoms"][0]["name_english"],
            "Loss of appetite",
        )
        self.assertEqual(
            result["symptoms"][0]["symptom_id"],
            symptom_id,
        )

    def test_create_calls_atomic_observation_and_symptom_function(self) -> None:
        farm_id = uuid4()
        observation_id = uuid4()
        recorded_by = uuid4()
        animal_id = uuid4()
        symptom_id = uuid4()
        now = datetime.now(timezone.utc).isoformat()
        row = {
            "observation_id": str(observation_id),
            "farm_id": str(farm_id),
            "animal_id": str(animal_id),
            "animal_group_id": None,
            "recorded_by": str(recorded_by),
            "severity": "moderate",
            "status": "active",
            "resolved_at": None,
            "notes": "Reduced appetite",
            "affected_count": 1,
            "symptom_start_date": None,
            "observed_at": now,
            "created_at": now,
            "updated_at": now,
            "deleted_at": None,
        }
        query = Mock()
        query.execute.return_value = SimpleNamespace(
            data={"observation": row}
        )
        client = Mock()
        client.rpc.return_value = query

        result = HealthObservationRepository(client).create(
            {
                "farm_id": str(farm_id),
                "recorded_by": str(recorded_by),
                "animal_id": str(animal_id),
                "severity": "moderate",
                "affected_count": 1,
                "symptom_start_date": None,
                "observed_at": None,
                "symptoms": [
                    {
                        "symptom_id": str(symptom_id),
                        "notes": "Observed at feeding",
                    }
                ],
            }
        )

        self.assertEqual(result, row)
        client.rpc.assert_called_once_with(
            "create_health_observation_with_symptoms",
            {
                "p_farm_id": str(farm_id),
                "p_recorded_by": str(recorded_by),
                "p_animal_id": str(animal_id),
                "p_animal_group_id": None,
                "p_severity": "moderate",
                "p_notes": None,
                "p_affected_count": 1,
                "p_symptom_start_date": None,
                "p_observed_at": None,
                "p_symptoms": [
                    {
                        "symptom_id": str(symptom_id),
                        "notes": "Observed at feeding",
                    }
                ],
            },
        )

    def test_create_maps_rls_insert_denial(self) -> None:
        query = Mock()
        query.execute.side_effect = APIError(
            {
                "message": "new row violates row-level security policy",
                "code": "42501",
                "details": None,
                "hint": None,
            }
        )
        client = Mock()
        client.rpc.return_value = query

        with self.assertRaises(HealthObservationPermissionError):
            HealthObservationRepository(client).create(
                {
                    "farm_id": str(uuid4()),
                    "recorded_by": str(uuid4()),
                    "severity": "mild",
                    "affected_count": 1,
                    "symptoms": [],
                }
            )

    def test_list_by_farm_filters_and_paginates(self) -> None:
        farm_id = str(uuid4())
        query = Mock()
        for method in ("select", "eq", "is_", "order", "range"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(data=[], count=3)
        client = Mock()
        client.table.return_value = query

        result = HealthObservationRepository(client).list_by_farm(
            farm_id,
            2,
            5,
        )

        self.assertEqual(result, ([], 3))
        client.table.assert_called_once_with("health_observation")
        self.assertIn(
            unittest.mock.call("farm_id", farm_id),
            query.eq.call_args_list,
        )
        self.assertEqual(query.eq.call_count, 1)
        query.is_.assert_called_once_with("deleted_at", "null")
        query.range.assert_called_once_with(5, 9)


class HealthObservationServiceTests(unittest.TestCase):
    def test_create_sets_farm_and_recorder_from_membership(self) -> None:
        farm_id = uuid4()
        observation_id = uuid4()
        recorded_by = uuid4()
        animal_id = uuid4()
        now = datetime.now(timezone.utc).isoformat()
        repository = Mock(spec=HealthObservationRepository)
        repository.create.return_value = {
            "observation_id": str(observation_id),
            "farm_id": str(farm_id),
            "animal_id": str(animal_id),
            "animal_group_id": None,
            "recorded_by": str(recorded_by),
            "severity": "moderate",
            "status": "active",
            "resolved_at": None,
            "notes": "Reduced appetite",
            "affected_count": 2,
            "symptom_start_date": None,
            "observed_at": now,
            "created_at": now,
            "updated_at": now,
            "deleted_at": None,
        }
        observation = HealthObservationCreate(
            animal_id=animal_id,
            severity="moderate",
            notes="Reduced appetite",
            affected_count=2,
            symptoms=[
                HealthObservationSymptomCreate(
                    symptom_id=uuid4(),
                    notes="Observed at feeding",
                )
            ],
        )

        result = HealthObservationService(repository).create_observation(
            farm_id,
            observation,
            [
                FarmRoleMembership(
                    farm_id=str(farm_id),
                    role_id="2",
                    membership_id=str(recorded_by),
                )
            ],
        )

        self.assertEqual(result.observation_id, observation_id)
        payload = repository.create.call_args.args[0]
        self.assertEqual(payload["farm_id"], str(farm_id))
        self.assertEqual(payload["recorded_by"], str(recorded_by))
        self.assertEqual(payload["affected_count"], 2)
        self.assertEqual(len(payload["symptoms"]), 1)

    def test_list_by_farm_returns_observations_with_page_meta(self) -> None:
        farm_id = uuid4()
        observation_id = uuid4()
        now = datetime.now(timezone.utc)
        repository = Mock(spec=HealthObservationRepository)
        repository.list_by_farm.return_value = (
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
                }
            ],
            12,
        )

        result = HealthObservationService(repository).list_by_farm(
            farm_id,
            [str(farm_id)],
            2,
            5,
        )

        self.assertEqual(result.data[0].observation_id, observation_id)
        self.assertEqual(
            result.meta,
            PageMeta(page=2, page_size=5, total=12, total_pages=3),
        )

    def test_get_detail_returns_named_related_records(self) -> None:
        farm_id = uuid4()
        observation_id = uuid4()
        now = datetime.now(timezone.utc).isoformat()
        repository = Mock(spec=HealthObservationRepository)
        repository.get_detail_by_id.return_value = {
            "observation_id": str(observation_id),
            "farm_id": str(farm_id),
            "animal_id": str(uuid4()),
            "animal_group_id": None,
            "recorded_by": str(uuid4()),
            "severity": "moderate",
            "status": "active",
            "resolved_at": None,
            "notes": "Reduced appetite",
            "affected_count": 1,
            "symptom_start_date": None,
            "observed_at": now,
            "created_at": now,
            "updated_at": now,
            "deleted_at": None,
            "animal_name": "Bessie",
            "animal_identifier_number": "COW-12",
            "animal_group_name": None,
            "recorded_by_name": "Alex Farmer",
            "symptoms": [
                {
                    "symptom_id": str(uuid4()),
                    "name": "Reduced appetite",
                    "name_english": "Loss of appetite",
                    "name_filipino": "Walang gana",
                    "notes": "Observed at feeding",
                }
            ],
        }

        result = HealthObservationService(repository).get_detail(
            farm_id,
            observation_id,
            [str(farm_id)],
        )

        self.assertEqual(result.animal_name, "Bessie")
        self.assertEqual(result.recorded_by_name, "Alex Farmer")
        self.assertEqual(result.symptoms[0].name_english, "Loss of appetite")
        repository.get_detail_by_id.assert_called_once_with(
            str(farm_id),
            str(observation_id),
        )

    def test_list_rejects_farm_without_membership(self) -> None:
        repository = Mock(spec=HealthObservationRepository)

        with self.assertRaises(HealthObservationFarmAccessDeniedError):
            HealthObservationService(repository).list_by_farm(
                uuid4(),
                [],
                1,
                10,
            )

        repository.list_by_farm.assert_not_called()


class HealthObservationControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.farm_id = uuid4()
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

    def test_create_observation_returns_created_response(self) -> None:
        observation_id = uuid4()
        animal_id = uuid4()
        membership_id = self.context.memberships[0].membership_id
        now = datetime.now(timezone.utc)
        self.service.create_observation.return_value = (
            HealthObservationResponse(
                observation_id=observation_id,
                farm_id=self.farm_id,
                animal_id=animal_id,
                animal_group_id=None,
                recorded_by=membership_id,
                severity="moderate",
                status="active",
                resolved_at=None,
                notes="Reduced appetite",
                affected_count=1,
                symptom_start_date=None,
                observed_at=now,
                created_at=now,
                updated_at=now,
                deleted_at=None,
            )
        )

        response = self.client.post(
            f"/me/health/observations/farms/{self.farm_id}",
            json={
                "animal_id": str(animal_id),
                "severity": "moderate",
                "notes": "Reduced appetite",
                "symptoms": [
                    {
                        "symptom_id": str(uuid4()),
                        "notes": "Observed at feeding",
                    }
                ],
            },
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["observation_id"], str(observation_id))
        self.service.create_observation.assert_called_once()

    def test_create_observation_rejects_missing_target(self) -> None:
        response = self.client.post(
            f"/me/health/observations/farms/{self.farm_id}",
            json={"severity": "mild"},
        )

        self.assertEqual(response.status_code, 422)
        self.service.create_observation.assert_not_called()

    def test_list_by_farm_returns_paginated_observations(self) -> None:
        self.service.list_by_farm.return_value = (
            HealthObservationListResponse(
                data=[],
                meta=PageMeta(page=2, page_size=5, total=12, total_pages=3),
            )
        )

        response = self.client.get(
            f"/me/health/observations/farms/{self.farm_id}"
            "?page=2&page_size=5"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], [])
        self.assertEqual(response.json()["meta"]["total_pages"], 3)
        self.service.list_by_farm.assert_called_once_with(
            self.farm_id,
            [str(self.farm_id)],
            2,
            5,
        )

    def test_get_observation_detail_includes_related_names(self) -> None:
        observation_id = uuid4()
        now = datetime.now(timezone.utc)
        self.service.get_detail.return_value = HealthObservationDetailResponse(
            observation_id=observation_id,
            farm_id=self.farm_id,
            animal_id=uuid4(),
            animal_group_id=None,
            recorded_by=uuid4(),
            severity="moderate",
            status="active",
            resolved_at=None,
            notes="Reduced appetite",
            affected_count=1,
            symptom_start_date=None,
            observed_at=now,
            created_at=now,
            updated_at=now,
            deleted_at=None,
            animal_name="Bessie",
            animal_identifier_number="COW-12",
            animal_group_name=None,
            recorded_by_name="Alex Farmer",
            symptoms=[
                {
                    "symptom_id": uuid4(),
                    "name": "Reduced appetite",
                    "name_english": "Loss of appetite",
                    "name_filipino": "Walang gana",
                    "notes": "Observed at feeding",
                }
            ],
        )

        response = self.client.get(
            f"/me/health/observations/farms/{self.farm_id}/{observation_id}"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["recorded_by_name"], "Alex Farmer")
        self.assertEqual(response.json()["animal_name"], "Bessie")
        self.assertEqual(
            response.json()["symptoms"][0]["name_english"],
            "Loss of appetite",
        )
        self.service.get_detail.assert_called_once_with(
            self.farm_id,
            observation_id,
            [str(self.farm_id)],
        )
