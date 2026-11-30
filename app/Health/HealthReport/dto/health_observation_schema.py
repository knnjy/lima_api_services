from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.common.dto.page_meta_dto import PageMeta


HealthObservationSeverity = Literal["mild", "moderate", "severe"]
HealthObservationStatus = Literal["active", "recovering", "resolved", "died"]


class HealthObservationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    observation_id: UUID
    farm_id: UUID
    animal_id: UUID | None
    animal_group_id: UUID | None
    recorded_by: UUID
    severity: HealthObservationSeverity
    status: HealthObservationStatus
    resolved_at: datetime | None
    notes: str | None
    affected_count: int = Field(gt=0)
    symptom_start_date: date | None
    observed_at: datetime
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


class HealthObservationListResponse(BaseModel):
    data: list[HealthObservationResponse]
    meta: PageMeta
