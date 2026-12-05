from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.common.dto.page_meta_dto import PageMeta


HealthObservationSeverity = Literal["mild", "moderate", "severe"]
HealthObservationStatus = Literal["active", "recovering", "resolved", "died"]


class HealthObservationSymptomCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symptom_id: UUID
    notes: str | None = None


class HealthObservationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    animal_id: UUID | None = None
    animal_group_id: UUID | None = None
    severity: HealthObservationSeverity = "mild"
    notes: str | None = None
    affected_count: int = Field(default=1, gt=0)
    symptom_start_date: date | None = None
    observed_at: datetime | None = None
    symptoms: list[HealthObservationSymptomCreate] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_observation(self) -> "HealthObservationCreate":
        if (self.animal_id is None) == (self.animal_group_id is None):
            raise ValueError("Provide exactly one of animal_id or animal_group_id")
        if self.observed_at is not None and self.observed_at.utcoffset() is None:
            raise ValueError("observed_at must include a timezone")
        symptom_ids = [symptom.symptom_id for symptom in self.symptoms]
        if len(symptom_ids) != len(set(symptom_ids)):
            raise ValueError("A symptom may only be added once per observation")
        return self


class HealthObservationStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: HealthObservationStatus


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


class HealthObservationSymptomResponse(BaseModel):
    symptom_id: UUID
    name: str
    name_english: str
    name_filipino: str | None
    notes: str | None


class HealthObservationDetailResponse(HealthObservationResponse):
    recorded_by_name: str | None = None
    animal_name: str | None = None
    animal_identifier_number: str | None = None
    animal_group_name: str | None = None
    symptoms: list[HealthObservationSymptomResponse] = Field(default_factory=list)


class HealthObservationListResponse(BaseModel):
    data: list[HealthObservationResponse]
    meta: PageMeta
