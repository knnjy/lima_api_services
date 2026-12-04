import unittest
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from postgrest.exceptions import APIError

from app.Authentication.dependencies import AuthenticatedUser
from app.Health.Vaccination.dao.vaccination_repository import (
    VaccinationRepository,
    VaccinationRecordPermissionError,
    VaccinationSchedulePermissionError,
)
from app.Health.Vaccination.dto.vaccination_schema import (
    VaccinationRecordCreate,
    VaccinationRecordResponse,
    VaccinationScheduleCreate,
    VaccinationScheduleResponse,
)
from app.Health.Vaccination.router.vaccination_router import router
from app.Health.Vaccination.services.vaccination_service import (
    VaccinationFarmAccessDeniedError,
    VaccinationOwnerRequiredError,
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


def schedule_row(farm_id, schedule_id, created_by, vaccine_id, animal_id):
    now = datetime.now(timezone.utc).isoformat()
    return {
        "schedule_id": str(schedule_id),
        "farm_id": str(farm_id),
        "animal_id": str(animal_id),
        "animal_group_id": None,
        "created_by": str(created_by),
        "vaccine_id": str(vaccine_id),
        "dosage": "2 ml",
        "due_date": "2026-12-15",
        "interval_days": None,
        "status": "pending",
        "remarks": None,
        "created_at": now,
        "updated_at": now,
        "deleted_at": None,
    }


def record_row(farm_id, created_by, vaccine_id, animal_id, schedule_id=None):
    now = datetime.now(timezone.utc).isoformat()
    return {
        "vaccination_id": str(uuid4()),
        "farm_id": str(farm_id),
        "schedule_id": str(schedule_id) if schedule_id else None,
        "animal_id": str(animal_id),
        "animal_group_id": None,
        "created_by": str(created_by),
        "vaccine_id": str(vaccine_id),
        "vaccinator": "Alex",
        "dosage_given": "2 ml",
        "outcome": "Normal",
        "head_count_vaccinated": 1,
        "vaccinated_on": date.today().isoformat(),
        "remarks": None,
        "created_at": now,
        "updated_at": now,
        "deleted_at": None,
    }


class VaccinationRecordCreateSchemaTests(unittest.TestCase):
    def test_requires_exactly_one_target(self) -> None:
        with self.assertRaises(ValidationError):
            VaccinationRecordCreate(vaccine_id=uuid4())

        with self.assertRaises(ValidationError):
            VaccinationRecordCreate(
                animal_id=uuid4(),
                animal_group_id=uuid4(),
                vaccine_id=uuid4(),
            )

    def test_requires_positive_head_count(self) -> None:
        with self.assertRaises(ValidationError):
            VaccinationRecordCreate(
                animal_id=uuid4(),
                vaccine_id=uuid4(),
                head_count_vaccinated=0,
            )


class VaccinationScheduleCreateSchemaTests(unittest.TestCase):
    def test_requires_exactly_one_target(self) -> None:
        with self.assertRaises(ValidationError):
            VaccinationScheduleCreate(
                vaccine_id=uuid4(),
                due_date=date(2026, 12, 15),
            )

        with self.assertRaises(ValidationError):
            VaccinationScheduleCreate(
                animal_id=uuid4(),
                animal_group_id=uuid4(),
                vaccine_id=uuid4(),
                due_date=date(2026, 12, 15),
            )

    def test_rejects_client_supplied_creator(self) -> None:
        with self.assertRaises(ValidationError):
            VaccinationScheduleCreate(
                animal_id=uuid4(),
                vaccine_id=uuid4(),
                due_date=date(2026, 12, 15),
                created_by=uuid4(),
            )


class VaccinationScheduleCreateRepositoryTests(unittest.TestCase):
    def test_create_inserts_and_returns_created_row(self) -> None:
        farm_id = uuid4()
        schedule_id = uuid4()
        created_by = uuid4()
        vaccine_id = uuid4()
        animal_id = uuid4()
        row = schedule_row(farm_id, schedule_id, created_by, vaccine_id, animal_id)
        query = Mock()
        query.insert.return_value = query
        query.select.return_value = query
        query.execute.return_value = SimpleNamespace(data=[row])
        client = Mock()
        client.table.return_value = query

        result = VaccinationRepository(client).create_schedule(
            {"farm_id": str(farm_id), "created_by": str(created_by)}
        )

        self.assertEqual(result, row)
        client.table.assert_called_once_with("vaccination_schedule")
        query.select.assert_called_once_with("*")

    def test_maps_rls_insert_denial(self) -> None:
        query = Mock()
        query.insert.return_value = query
        query.select.return_value = query
        query.execute.side_effect = APIError(
            {
                "message": "new row violates row-level security policy",
                "code": "42501",
                "details": None,
                "hint": None,
            }
        )
        client = Mock()
        client.table.return_value = query

        with self.assertRaises(VaccinationSchedulePermissionError):
            VaccinationRepository(client).create_schedule({})


class VaccinationRecordCreateRepositoryTests(unittest.TestCase):
    def test_create_inserts_and_returns_created_row(self) -> None:
        farm_id = uuid4()
        created_by = uuid4()
        vaccine_id = uuid4()
        animal_id = uuid4()
        row = record_row(farm_id, created_by, vaccine_id, animal_id)
        query = Mock()
        query.insert.return_value = query
        query.select.return_value = query
        query.execute.return_value = SimpleNamespace(data=[row])
        client = Mock()
        client.table.return_value = query

        result = VaccinationRepository(client).create_record(
            {"farm_id": str(farm_id), "created_by": str(created_by)}
        )

        self.assertEqual(result, row)
        client.table.assert_called_once_with("vaccination_record")
        query.select.assert_called_once_with("*")

    def test_maps_rls_insert_denial(self) -> None:
        query = Mock()
        query.insert.return_value = query
        query.select.return_value = query
        query.execute.side_effect = APIError(
            {
                "message": "new row violates row-level security policy",
                "code": "42501",
                "details": None,
                "hint": None,
            }
        )
        client = Mock()
        client.table.return_value = query

        with self.assertRaises(VaccinationRecordPermissionError):
            VaccinationRepository(client).create_record({})


class VaccinationRecordCreateServiceTests(unittest.TestCase):
    def test_sets_farm_and_creator_from_worker_membership(self) -> None:
        farm_id = uuid4()
        membership_id = uuid4()
        schedule_id = uuid4()
        vaccine_id = uuid4()
        animal_id = uuid4()
        repository = Mock(spec=VaccinationRepository)
        repository.create_record.return_value = record_row(
            farm_id,
            membership_id,
            vaccine_id,
            animal_id,
            schedule_id,
        )
        record = VaccinationRecordCreate(
            animal_id=animal_id,
            schedule_id=schedule_id,
            vaccine_id=vaccine_id,
            vaccinator="Alex",
            dosage_given="2 ml",
            outcome="Normal",
        )

        result = VaccinationService(repository).create_record(
            farm_id,
            record,
            [
                FarmRoleMembership(
                    farm_id=str(farm_id),
                    role_id="2",
                    membership_id=str(membership_id),
                )
            ],
        )

        self.assertIsInstance(result, VaccinationRecordResponse)
        payload = repository.create_record.call_args.args[0]
        self.assertEqual(payload["farm_id"], str(farm_id))
        self.assertEqual(payload["created_by"], str(membership_id))
        self.assertEqual(payload["schedule_id"], str(schedule_id))
        self.assertNotIn("vaccinated_on", payload)

    def test_rejects_nonmember_without_attempting_insert(self) -> None:
        repository = Mock(spec=VaccinationRepository)
        record = VaccinationRecordCreate(
            animal_id=uuid4(),
            vaccine_id=uuid4(),
        )

        with self.assertRaises(VaccinationFarmAccessDeniedError):
            VaccinationService(repository).create_record(
                farm_id=uuid4(),
                record=record,
                memberships=[],
            )

        repository.create_record.assert_not_called()


class VaccinationScheduleCreateServiceTests(unittest.TestCase):
    def test_sets_farm_and_owner_membership_from_auth_context(self) -> None:
        farm_id = uuid4()
        membership_id = uuid4()
        schedule_id = uuid4()
        vaccine_id = uuid4()
        animal_id = uuid4()
        repository = Mock(spec=VaccinationRepository)
        repository.create_schedule.return_value = schedule_row(
            farm_id,
            schedule_id,
            membership_id,
            vaccine_id,
            animal_id,
        )
        schedule = VaccinationScheduleCreate(
            animal_id=animal_id,
            vaccine_id=vaccine_id,
            dosage="2 ml",
            due_date=date(2026, 12, 15),
        )

        result = VaccinationService(repository).create_schedule(
            farm_id,
            schedule,
            [
                FarmRoleMembership(
                    farm_id=str(farm_id),
                    role_id="1",
                    membership_id=str(membership_id),
                )
            ],
        )

        self.assertEqual(result.schedule_id, schedule_id)
        payload = repository.create_schedule.call_args.args[0]
        self.assertEqual(payload["farm_id"], str(farm_id))
        self.assertEqual(payload["created_by"], str(membership_id))
        self.assertNotIn("status", payload)
        self.assertEqual(result.status, "pending")

    def test_rejects_worker_without_attempting_insert(self) -> None:
        farm_id = uuid4()
        repository = Mock(spec=VaccinationRepository)
        schedule = VaccinationScheduleCreate(
            animal_id=uuid4(),
            vaccine_id=uuid4(),
            due_date=date(2026, 12, 15),
        )

        with self.assertRaises(VaccinationOwnerRequiredError):
            VaccinationService(repository).create_schedule(
                farm_id,
                schedule,
                [
                    FarmRoleMembership(
                        farm_id=str(farm_id),
                        role_id="2",
                        membership_id=str(uuid4()),
                    )
                ],
            )

        repository.create_schedule.assert_not_called()


class VaccinationScheduleCreateControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.farm_id = uuid4()
        self.context = AuthenticatedFarmUser(
            AuthenticatedUser(SimpleNamespace(id=uuid4()), "access-token"),
            [
                FarmRoleMembership(
                    farm_id=str(self.farm_id),
                    role_id="1",
                    membership_id=str(uuid4()),
                )
            ],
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

    def test_create_schedule_returns_created_response(self) -> None:
        schedule_id = uuid4()
        vaccine_id = uuid4()
        animal_id = uuid4()
        membership = self.context.memberships[0]
        self.service.create_schedule.return_value = (
            VaccinationScheduleResponse.model_validate(
                schedule_row(
                    self.farm_id,
                    schedule_id,
                    membership.membership_id,
                    vaccine_id,
                    animal_id,
                )
            )
        )

        response = self.client.post(
            f"/me/health/vaccination-schedules/farms/{self.farm_id}",
            json={
                "animal_id": str(animal_id),
                "vaccine_id": str(vaccine_id),
                "dosage": "2 ml",
                "due_date": "2026-12-15",
            },
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["schedule_id"], str(schedule_id))
        self.service.create_schedule.assert_called_once()

    def test_create_schedule_rejects_missing_target(self) -> None:
        response = self.client.post(
            f"/me/health/vaccination-schedules/farms/{self.farm_id}",
            json={
                "vaccine_id": str(uuid4()),
                "due_date": "2026-12-15",
            },
        )

        self.assertEqual(response.status_code, 422)
        self.service.create_schedule.assert_not_called()


class VaccinationRecordCreateControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.farm_id = uuid4()
        self.context = AuthenticatedFarmUser(
            AuthenticatedUser(SimpleNamespace(id=uuid4()), "access-token"),
            [
                FarmRoleMembership(
                    farm_id=str(self.farm_id),
                    role_id="2",
                    membership_id=str(uuid4()),
                )
            ],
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

    def test_create_record_returns_created_response(self) -> None:
        membership = self.context.memberships[0]
        vaccine_id = uuid4()
        animal_id = uuid4()
        row = record_row(
            self.farm_id,
            membership.membership_id,
            vaccine_id,
            animal_id,
        )
        self.service.create_record.return_value = (
            VaccinationRecordResponse.model_validate(row)
        )

        response = self.client.post(
            f"/me/health/vaccination-records/farms/{self.farm_id}",
            json={
                "animal_id": str(animal_id),
                "vaccine_id": str(vaccine_id),
                "vaccinator": "Alex",
                "dosage_given": "2 ml",
            },
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.json()["vaccination_id"],
            row["vaccination_id"],
        )
        self.service.create_record.assert_called_once()

    def test_create_record_rejects_missing_target(self) -> None:
        response = self.client.post(
            f"/me/health/vaccination-records/farms/{self.farm_id}",
            json={"vaccine_id": str(uuid4())},
        )

        self.assertEqual(response.status_code, 422)
        self.service.create_record.assert_not_called()
