import unittest
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.Authentication.dependencies import AuthenticatedUser
from app.Health.Vaccination.dao.vaccination_repository import (
    VaccinationRepository,
)
from app.Health.Vaccination.dto.vaccination_schema import (
    VaccinationRecordListResponse,
    VaccinationScheduleListResponse,
)
from app.Health.Vaccination.router.vaccination_router import router
from app.Health.Vaccination.services.vaccination_service import (
    VaccinationFarmAccessDeniedError,
    VaccinationService,
)
from app.Health.Vaccination.utils.vaccination_dependencies import (
    get_vaccination_service,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    FarmRoleMembership,
    get_authenticated_farm_user,
)
from app.common.dto.page_meta_dto import PageMeta


class VaccinationRepositoryTests(unittest.TestCase):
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
        self.query.execute.return_value = SimpleNamespace(data=[], count=4)
        self.client = Mock()
        self.client.table.return_value = self.query
        self.repository = VaccinationRepository(self.client)

    def test_list_schedules_filters_and_paginates(self) -> None:
        farm_id = str(uuid4())
        vaccine_id = uuid4()
        animal_id = uuid4()

        result = self.repository.list_schedules(
            farm_id,
            2,
            5,
            "pending",
            date(2026, 12, 1),
            date(2026, 12, 31),
            vaccine_id,
            2,
            animal_id,
            None,
        )

        self.assertEqual(result, ([], 4))
        self.client.table.assert_called_once_with("vaccination_schedule")
        self.assertIn(
            unittest.mock.call("status", "pending"),
            self.query.eq.call_args_list,
        )
        self.assertIn(
            unittest.mock.call("vaccine_id", str(vaccine_id)),
            self.query.eq.call_args_list,
        )
        self.assertIn(
            unittest.mock.call("animal.species_id", 2),
            self.query.eq.call_args_list,
        )
        self.query.gte.assert_called_once_with("due_date", "2026-12-01")
        self.query.lte.assert_called_once_with("due_date", "2026-12-31")
        self.query.or_.assert_called_once_with(
            "animal.not.is.null,animal_group.not.is.null"
        )
        self.query.range.assert_called_once_with(5, 9)

    def test_list_records_filters_and_paginates(self) -> None:
        farm_id = str(uuid4())
        schedule_id = uuid4()
        group_id = uuid4()

        result = self.repository.list_records(
            farm_id,
            1,
            10,
            None,
            schedule_id,
            3,
            None,
            group_id,
            date(2026, 10, 1),
            date(2026, 10, 31),
        )

        self.assertEqual(result, ([], 4))
        self.client.table.assert_called_once_with("vaccination_record")
        self.assertIn(
            unittest.mock.call("schedule_id", str(schedule_id)),
            self.query.eq.call_args_list,
        )
        self.assertIn(
            unittest.mock.call("animal_group_id", str(group_id)),
            self.query.eq.call_args_list,
        )
        self.query.gte.assert_called_once_with(
            "vaccinated_on",
            "2026-10-01",
        )
        self.query.lte.assert_called_once_with(
            "vaccinated_on",
            "2026-10-31",
        )
        self.query.range.assert_called_once_with(0, 9)


class VaccinationServiceTests(unittest.TestCase):
    def test_list_schedules_returns_page_meta(self) -> None:
        farm_id = uuid4()
        schedule_id = uuid4()
        now = datetime.now(timezone.utc).isoformat()
        repository = Mock(spec=VaccinationRepository)
        repository.list_schedules.return_value = (
            [
                {
                    "schedule_id": str(schedule_id),
                    "farm_id": str(farm_id),
                    "animal_id": str(uuid4()),
                    "animal_group_id": None,
                    "created_by": str(uuid4()),
                    "vaccine_id": str(uuid4()),
                    "dosage": "2 ml",
                    "due_date": "2026-12-01",
                    "interval_days": None,
                    "status": "pending",
                    "remarks": None,
                    "created_at": now,
                    "updated_at": now,
                    "deleted_at": None,
                }
            ],
            12,
        )

        result = VaccinationService(repository).list_schedules(
            farm_id,
            [str(farm_id)],
            2,
            5,
            "pending",
            None,
            None,
            None,
            None,
            None,
            None,
        )

        self.assertEqual(result.data[0].schedule_id, schedule_id)
        self.assertEqual(
            result.meta,
            PageMeta(page=2, page_size=5, total=12, total_pages=3),
        )

    def test_list_records_checks_farm_membership_before_query(self) -> None:
        repository = Mock(spec=VaccinationRepository)

        with self.assertRaises(VaccinationFarmAccessDeniedError):
            VaccinationService(repository).list_records(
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
            )

        repository.list_records.assert_not_called()


class VaccinationControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.farm_id = uuid4()
        self.context = AuthenticatedFarmUser(
            AuthenticatedUser(SimpleNamespace(id=uuid4()), "access-token"),
            [FarmRoleMembership(str(self.farm_id), "1")],
        )
        self.service = Mock(spec=VaccinationService)
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_authenticated_farm_user] = (
            lambda: self.context
        )
        self.app.dependency_overrides[get_vaccination_service] = (
            lambda: self.service
        )
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()

    def test_list_schedule_route_passes_status_and_pagination(self) -> None:
        self.service.list_schedules.return_value = VaccinationScheduleListResponse(
            data=[],
            meta=PageMeta(page=2, page_size=5, total=12, total_pages=3),
        )

        response = self.client.get(
            f"/me/health/vaccination-schedules/farms/{self.farm_id}"
            "?status=pending&page=2&page_size=5"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["meta"]["total_pages"], 3)
        self.service.list_schedules.assert_called_once_with(
            self.farm_id,
            [str(self.farm_id)],
            2,
            5,
            "pending",
            None,
            None,
            None,
            None,
            None,
            None,
        )

    def test_incoming_schedules_route_returns_pending_schedules_due_within_three_days(
        self,
    ) -> None:
        self.service.list_schedules.return_value = VaccinationScheduleListResponse(
            data=[],
            meta=PageMeta(page=2, page_size=5, total=0, total_pages=0),
        )
        today = date(2026, 12, 5)

        with patch(
            "app.Health.Vaccination.controllers.vaccination_controller.date"
        ) as mocked_date:
            mocked_date.today.return_value = today
            response = self.client.get(
                f"/me/health/vaccination-schedules/farms/{self.farm_id}"
                "/incoming?page=2&page_size=5"
            )

        self.assertEqual(response.status_code, 200)
        self.service.list_schedules.assert_called_once_with(
            self.farm_id,
            [str(self.farm_id)],
            2,
            5,
            "pending",
            today,
            date(2026, 12, 8),
            None,
            None,
            None,
            None,
        )

    def test_list_record_route_returns_page(self) -> None:
        self.service.list_records.return_value = VaccinationRecordListResponse(
            data=[],
            meta=PageMeta(page=1, page_size=10, total=0, total_pages=0),
        )

        response = self.client.get(
            f"/me/health/vaccination-records/farms/{self.farm_id}"
            "?vaccinated_from=2026-10-01&vaccinated_to=2026-10-31"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], [])
        self.service.list_records.assert_called_once_with(
            self.farm_id,
            [str(self.farm_id)],
            1,
            10,
            None,
            None,
            None,
            None,
            None,
            date(2026, 10, 1),
            date(2026, 10, 31),
        )
