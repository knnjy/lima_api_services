import unittest
from datetime import date, datetime, timezone
from uuid import uuid4

from pydantic import ValidationError

from app.Health.HealthReport.dto.health_observation_schema import (
    HealthObservationCreate,
    HealthObservationListResponse,
    HealthObservationResponse,
)


class HealthObservationSchemaTests(unittest.TestCase):
    def test_create_requires_exactly_one_target_and_forbids_server_fields(self) -> None:
        with self.assertRaises(ValidationError):
            HealthObservationCreate(
                severity="moderate",
                affected_count=2,
            )

        with self.assertRaises(ValidationError):
            HealthObservationCreate(
                animal_id=uuid4(),
                animal_group_id=uuid4(),
                severity="moderate",
            )

        with self.assertRaises(ValidationError):
            HealthObservationCreate(
                animal_id=uuid4(),
                farm_id=uuid4(),
                observed_at=datetime.now(timezone.utc),
            )

    def test_create_rejects_duplicate_symptom_ids(self) -> None:
        symptom_id = uuid4()
        with self.assertRaises(ValidationError):
            HealthObservationCreate(
                animal_id=uuid4(),
                symptoms=[
                    {"symptom_id": symptom_id},
                    {"symptom_id": symptom_id},
                ],
            )

    def test_response_schema_matches_observation_row_and_page_meta(self) -> None:
        farm_id = uuid4()
        observation_id = uuid4()
        now = datetime.now(timezone.utc)
        row = {
            "observation_id": observation_id,
            "farm_id": farm_id,
            "animal_id": uuid4(),
            "animal_group_id": None,
            "recorded_by": uuid4(),
            "severity": "moderate",
            "status": "active",
            "resolved_at": None,
            "notes": "Reduced appetite",
            "affected_count": 1,
            "symptom_start_date": date(2026, 11, 29),
            "observed_at": now,
            "created_at": now,
            "updated_at": now,
            "deleted_at": None,
        }

        response = HealthObservationResponse.model_validate(row)
        page = HealthObservationListResponse(
            data=[response],
            meta={"page": 1, "page_size": 10, "total": 1, "total_pages": 1},
        )

        self.assertEqual(page.data[0].observation_id, observation_id)
        self.assertEqual(page.data[0].farm_id, farm_id)
        self.assertEqual(page.meta.total, 1)

    def test_response_schema_rejects_invalid_status(self) -> None:
        with self.assertRaises(ValidationError):
            HealthObservationResponse.model_validate(
                {
                    "observation_id": uuid4(),
                    "farm_id": uuid4(),
                    "animal_id": uuid4(),
                    "animal_group_id": None,
                    "recorded_by": uuid4(),
                    "severity": "mild",
                    "status": "unknown",
                    "resolved_at": None,
                    "notes": None,
                    "affected_count": 1,
                    "symptom_start_date": None,
                    "observed_at": datetime.now(timezone.utc),
                    "created_at": datetime.now(timezone.utc),
                    "updated_at": datetime.now(timezone.utc),
                    "deleted_at": None,
                }
            )
