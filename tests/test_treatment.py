import unittest
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.Authentication.dependencies import AuthenticatedUser
from app.Health.Treatment.dao.treatment_repository import TreatmentRepository
from app.Health.Treatment.dto.treatment_schema import (
    TreatmentLogListResponse,
    TreatmentScheduleListResponse,
)
from app.Health.Treatment.router.treatment_router import router
from app.Health.Treatment.services.treatment_service import (
    TreatmentFarmAccessDeniedError,
    TreatmentService,
)
from app.Health.Treatment.utils.treatment_dependencies import (
    get_treatment_service,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    FarmRoleMembership,
    get_authenticated_farm_user,
)
from app.common.dto.page_meta_dto import PageMeta


class TreatmentRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.query = Mock()
        for method in (
            "select",
            "eq",
            "is_",
            "gte",
            "lte",
            "or_",
            "order",
            "range",
        ):
            getattr(self.query, method).return_value = self.query
        self.query.execute.return_value = SimpleNamespace(data=[], count=2)
        self.client = Mock()
        self.client.table.return_value = self.query
        self.repository = TreatmentRepository(self.client)

    def test_list_schedules_filters_and_paginates(self) -> None:
        farm_id = str(uuid4())
        medicine_id = uuid4()

        result = self.repository.list_schedules(
            farm_id,
            2,
            5,
            "deworming",
            "pending",
            date(2026, 12, 1),
            date(2026, 12, 31),
            medicine_id,
            2,
            None,
            None,
        )

        self.assertEqual(result, ([], 2))
        self.client.table.assert_called_once_with("treatment_schedule")
        self.assertIn(
            unittest.mock.call("treatment_type", "deworming"),
            self.query.eq.call_args_list,
        )
        self.assertIn(
            unittest.mock.call("status", "pending"),
            self.query.eq.call_args_list,
        )
        self.assertIn(
            unittest.mock.call("medicine_id", str(medicine_id)),
            self.query.eq.call_args_list,
        )
        self.query.gte.assert_called_once_with("due_date", "2026-12-01")
        self.query.lte.assert_called_once_with("due_date", "2026-12-31")
        self.query.or_.assert_called_once_with(
            "animal.not.is.null,animal_group.not.is.null"
        )
        self.query.range.assert_called_once_with(5, 9)

    def test_list_logs_filters_and_paginates(self) -> None:
        farm_id = str(uuid4())
        medicine_id = uuid4()
        symptom_id = uuid4()
        observation_id = uuid4()
        schedule_id = uuid4()
        administered_from = datetime(2026, 10, 1, tzinfo=timezone.utc)
        administered_to = datetime(2026, 10, 31, tzinfo=timezone.utc)

        result = self.repository.list_logs(
            farm_id,
            1,
            10,
            "medicine",
            "ongoing",
            medicine_id,
            symptom_id,
            observation_id,
            schedule_id,
            2,
            None,
            None,
            administered_from,
            administered_to,
            date(2026, 11, 1),
            date(2026, 12, 1),
        )

        self.assertEqual(result, ([], 2))
        self.client.table.assert_called_once_with("treatment_log")
        self.assertIn(
            unittest.mock.call("treatment_type", "medicine"),
            self.query.eq.call_args_list,
        )
        self.assertIn(
            unittest.mock.call("status", "ongoing"),
            self.query.eq.call_args_list,
        )
        self.assertIn(
            unittest.mock.call("symptom_id", str(symptom_id)),
            self.query.eq.call_args_list,
        )
        self.assertIn(
            unittest.mock.call("observation_id", str(observation_id)),
            self.query.eq.call_args_list,
        )
        self.query.gte.assert_any_call(
            "administered_at",
            administered_from.isoformat(),
        )
        self.query.lte.assert_any_call(
            "administered_at",
            administered_to.isoformat(),
        )
        self.query.gte.assert_any_call("withdrawal_end_date", "2026-11-01")
        self.query.lte.assert_any_call("withdrawal_end_date", "2026-12-01")
        self.query.range.assert_called_once_with(0, 9)


class TreatmentServiceTests(unittest.TestCase):
    def test_list_schedules_returns_page_meta(self) -> None:
        farm_id = uuid4()
        schedule_id = uuid4()
        now = datetime.now(timezone.utc).isoformat()
        repository = Mock(spec=TreatmentRepository)
        repository.list_schedules.return_value = (
            [
                {
                    "treatment_schedule_id": str(schedule_id),
                    "farm_id": str(farm_id),
                    "animal_id": str(uuid4()),
                    "animal_group_id": None,
                    "created_by": str(uuid4()),
                    "treatment_type": "deworming",
                    "medicine_id": None,
                    "dosage": None,
                    "due_date": "2026-12-01",
                    "interval_days": None,
                    "status": "pending",
                    "remarks": None,
                    "created_at": now,
                    "updated_at": now,
                    "deleted_at": None,
                }
            ],
            11,
        )

        result = TreatmentService(repository).list_schedules(
            farm_id,
            [str(farm_id)],
            2,
            5,
            "deworming",
            "pending",
            None,
            None,
            None,
            None,
            None,
            None,
        )

        self.assertEqual(result.data[0].treatment_schedule_id, schedule_id)
        self.assertEqual(
            result.meta,
            PageMeta(page=2, page_size=5, total=11, total_pages=3),
        )

    def test_list_logs_validates_log_fields(self) -> None:
        farm_id = uuid4()
        treatment_id = uuid4()
        now = datetime.now(timezone.utc).isoformat()
        repository = Mock(spec=TreatmentRepository)
        repository.list_logs.return_value = (
            [
                {
                    "treatment_id": str(treatment_id),
                    "farm_id": str(farm_id),
                    "animal_id": None,
                    "animal_group_id": str(uuid4()),
                    "observation_id": None,
                    "treatment_schedule_id": None,
                    "symptom_id": None,
                    "recorded_by": str(uuid4()),
                    "treatment_type": "deworming",
                    "status": "ongoing",
                    "medicine_id": str(uuid4()),
                    "head_count_treated": 8,
                    "dosage": "10 ml",
                    "administered_at": now,
                    "withdrawal_end_date": "2026-12-10",
                    "remarks": None,
                    "created_at": now,
                    "updated_at": now,
                    "deleted_at": None,
                }
            ],
            1,
        )

        result = TreatmentService(repository).list_logs(
            farm_id,
            [str(farm_id)],
            1,
            10,
            "deworming",
            "ongoing",
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
        )

        self.assertEqual(result.data[0].treatment_id, treatment_id)
        self.assertEqual(result.data[0].head_count_treated, 8)
        self.assertEqual(result.data[0].withdrawal_end_date, date(2026, 12, 10))

    def test_list_logs_checks_farm_membership_before_query(self) -> None:
        repository = Mock(spec=TreatmentRepository)

        with self.assertRaises(TreatmentFarmAccessDeniedError):
            TreatmentService(repository).list_logs(
                uuid4(),
                [],
                1,
                10,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
            )

        repository.list_logs.assert_not_called()


class TreatmentControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.farm_id = uuid4()
        self.context = AuthenticatedFarmUser(
            AuthenticatedUser(SimpleNamespace(id=uuid4()), "access-token"),
            [FarmRoleMembership(str(self.farm_id), "1")],
        )
        self.service = Mock(spec=TreatmentService)
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_authenticated_farm_user] = (
            lambda: self.context
        )
        self.app.dependency_overrides[get_treatment_service] = (
            lambda: self.service
        )
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()

    def test_list_schedules_route(self) -> None:
        self.service.list_schedules.return_value = TreatmentScheduleListResponse(
            data=[],
            meta=PageMeta(page=2, page_size=5, total=11, total_pages=3),
        )

        response = self.client.get(
            f"/me/health/treatment-schedules/farms/{self.farm_id}"
            "?treatment_type=deworming&status=pending&page=2&page_size=5"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["meta"]["total_pages"], 3)
        self.service.list_schedules.assert_called_once_with(
            self.farm_id,
            [str(self.farm_id)],
            2,
            5,
            "deworming",
            "pending",
            None,
            None,
            None,
            None,
            None,
            None,
        )

    def test_list_logs_route(self) -> None:
        self.service.list_logs.return_value = TreatmentLogListResponse(
            data=[],
            meta=PageMeta(page=1, page_size=10, total=0, total_pages=0),
        )

        response = self.client.get(
            f"/me/health/treatments/farms/{self.farm_id}"
            "?status=ongoing&withdrawal_end_from=2026-11-30"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], [])
        self.service.list_logs.assert_called_once_with(
            self.farm_id,
            [str(self.farm_id)],
            1,
            10,
            None,
            "ongoing",
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            date(2026, 11, 30),
            None,
        )
