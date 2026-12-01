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
    VaccinationScheduleAlreadyUpdatedError as RepositoryAlreadyUpdatedError,
)
from app.Health.Vaccination.dto.vaccination_schema import (
    VaccinationRecordResponse,
    VaccinationScheduleResponse,
    VaccinationScheduleStatusUpdate,
    VaccinationScheduleStatusUpdateResponse,
)
from app.Health.Vaccination.router.vaccination_router import router
from app.Health.Vaccination.services.vaccination_service import (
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


def completion_response(farm_id, schedule_id, membership_id, animal_id):
    now = datetime.now(timezone.utc)
    schedule = VaccinationScheduleResponse(
        schedule_id=schedule_id,
        farm_id=farm_id,
        animal_id=animal_id,
        animal_group_id=None,
        created_by=membership_id,
        vaccine_id=uuid4(),
        dosage="2 ml",
        due_date=date(2026, 12, 15),
        interval_days=None,
        status="done",
        remarks=None,
        created_at=now,
        updated_at=now,
        deleted_at=None,
    )
    record = VaccinationRecordResponse(
        vaccination_id=uuid4(),
        farm_id=farm_id,
        schedule_id=schedule_id,
        animal_id=animal_id,
        animal_group_id=None,
        created_by=membership_id,
        vaccine_id=schedule.vaccine_id,
        vaccinator="Alex",
        dosage_given="2 ml",
        outcome="Normal",
        head_count_vaccinated=1,
        vaccinated_on=date(2026, 12, 15),
        remarks=None,
        created_at=now,
        updated_at=now,
        deleted_at=None,
    )
    return VaccinationScheduleStatusUpdateResponse(
        schedule=schedule,
        record=record,
    )


class VaccinationScheduleStatusUpdateSchemaTests(unittest.TestCase):
    def test_requires_record_details_only_for_done(self) -> None:
        with self.assertRaises(ValidationError):
            VaccinationScheduleStatusUpdate(
                status="skipped",
                head_count_vaccinated=2,
            )

        self.assertEqual(
            VaccinationScheduleStatusUpdate(status="pending").status,
            "pending",
        )
        self.assertEqual(
            VaccinationScheduleStatusUpdate(
                status="done",
                head_count_vaccinated=3,
            ).head_count_vaccinated,
            3,
        )


class VaccinationScheduleStatusUpdateRepositoryTests(unittest.TestCase):
    def test_update_uses_authenticated_rpc_and_returns_result(self) -> None:
        farm_id = str(uuid4())
        schedule_id = uuid4()
        result = {
            "schedule": {"status": "done"},
            "record": {"vaccination_id": str(uuid4())},
        }
        query = Mock()
        query.execute.return_value = SimpleNamespace(data=result)
        client = Mock()
        client.rpc.return_value = query
        update = VaccinationScheduleStatusUpdate(
            status="done",
            head_count_vaccinated=4,
            vaccinated_on=date(2026, 12, 15),
            vaccinator="Alex",
            outcome="Normal",
            remarks="No reaction",
        )

        response = VaccinationRepository(client).update_schedule_status(
            farm_id,
            schedule_id,
            update.model_dump(mode="json"),
        )

        self.assertEqual(response, result)
        client.rpc.assert_called_once_with(
            "update_vaccination_schedule_status",
            {
                "p_farm_id": farm_id,
                "p_schedule_id": str(schedule_id),
                "p_status": "done",
                "p_head_count_vaccinated": 4,
                "p_vaccinated_on": "2026-12-15",
                "p_vaccinator": "Alex",
                "p_outcome": "Normal",
                "p_remarks": "No reaction",
            },
        )

    def test_maps_duplicate_completion_to_conflict_error(self) -> None:
        query = Mock()
        query.execute.side_effect = APIError(
            {
                "message": "Vaccination schedule has already been completed",
                "code": "23505",
                "details": None,
                "hint": None,
            }
        )
        client = Mock()
        client.rpc.return_value = query

        with self.assertRaises(RepositoryAlreadyUpdatedError):
            VaccinationRepository(client).update_schedule_status(
                str(uuid4()),
                uuid4(),
                {"status": "done"},
            )


class VaccinationScheduleStatusUpdateControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.farm_id = uuid4()
        self.schedule_id = uuid4()
        self.animal_id = uuid4()
        membership_id = uuid4()
        self.context = AuthenticatedFarmUser(
            AuthenticatedUser(SimpleNamespace(id=uuid4()), "access-token"),
            [
                FarmRoleMembership(
                    farm_id=str(self.farm_id),
                    role_id="2",
                    membership_id=str(membership_id),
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

    def test_worker_can_request_completion_and_receives_record(self) -> None:
        membership_id = self.context.memberships[0].membership_id
        self.service.update_schedule_status.return_value = completion_response(
            self.farm_id,
            self.schedule_id,
            membership_id,
            self.animal_id,
        )

        response = self.client.post(
            f"/me/health/vaccination-schedules/farms/{self.farm_id}"
            f"/{self.schedule_id}/status",
            json={
                "status": "done",
                "vaccinator": "Alex",
                "outcome": "Normal",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["schedule"]["status"], "done")
        self.assertEqual(response.json()["record"]["head_count_vaccinated"], 1)
        self.service.update_schedule_status.assert_called_once()

    def test_rejects_record_fields_for_non_done_status(self) -> None:
        response = self.client.post(
            f"/me/health/vaccination-schedules/farms/{self.farm_id}"
            f"/{self.schedule_id}/status",
            json={"status": "skipped", "remarks": "Not available"},
        )

        self.assertEqual(response.status_code, 422)
        self.service.update_schedule_status.assert_not_called()
