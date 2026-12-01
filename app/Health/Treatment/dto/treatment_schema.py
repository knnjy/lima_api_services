from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.common.dto.page_meta_dto import PageMeta


TreatmentType = Literal[
    "medicine",
    "antibiotic",
    "deworming",
    "vitamin",
    "wound_care",
    "other",
]
TreatmentScheduleStatus = Literal["pending", "done", "skipped"]
TreatmentLogStatus = Literal["ongoing", "completed", "stopped"]


class TreatmentScheduleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    animal_id: UUID | None = None
    animal_group_id: UUID | None = None
    treatment_type: TreatmentType = "deworming"
    medicine_id: UUID | None = None
    dosage: str | None = None
    due_date: date
    interval_days: int | None = Field(default=None, gt=0)
    remarks: str | None = None

    @model_validator(mode="after")
    def validate_single_target(self) -> "TreatmentScheduleCreate":
        if (self.animal_id is None) == (self.animal_group_id is None):
            raise ValueError("Provide exactly one of animal_id or animal_group_id")
        return self


class TreatmentScheduleStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TreatmentScheduleStatus
    medicine_id: UUID | None = None
    head_count_treated: int | None = Field(default=None, gt=0)
    administered_at: datetime | None = None
    withdrawal_end_date: date | None = None
    dosage: str | None = None
    remarks: str | None = None

    @model_validator(mode="after")
    def validate_log_details(self) -> "TreatmentScheduleStatusUpdate":
        if self.status != "done" and any(
            value is not None
            for value in (
                self.medicine_id,
                self.head_count_treated,
                self.administered_at,
                self.withdrawal_end_date,
                self.dosage,
                self.remarks,
            )
        ):
            raise ValueError(
                "Treatment log details are only valid when status is done"
            )
        if (
            self.administered_at is not None
            and self.administered_at.utcoffset() is None
        ):
            raise ValueError("administered_at must include a timezone")
        return self


class TreatmentScheduleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    treatment_schedule_id: UUID
    farm_id: UUID
    animal_id: UUID | None
    animal_group_id: UUID | None
    created_by: UUID
    treatment_type: TreatmentType
    medicine_id: UUID | None
    dosage: str | None
    due_date: date
    interval_days: int | None = Field(default=None, gt=0)
    status: TreatmentScheduleStatus
    remarks: str | None
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


class TreatmentScheduleListResponse(BaseModel):
    data: list[TreatmentScheduleResponse]
    meta: PageMeta


class TreatmentLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    treatment_id: UUID
    farm_id: UUID
    animal_id: UUID | None
    animal_group_id: UUID | None
    observation_id: UUID | None
    treatment_schedule_id: UUID | None
    symptom_id: UUID | None
    recorded_by: UUID
    treatment_type: TreatmentType
    status: TreatmentLogStatus
    medicine_id: UUID
    head_count_treated: int = Field(gt=0)
    dosage: str | None
    administered_at: datetime
    withdrawal_end_date: date | None
    remarks: str | None
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


class TreatmentLogListResponse(BaseModel):
    data: list[TreatmentLogResponse]
    meta: PageMeta


class TreatmentScheduleStatusUpdateResponse(BaseModel):
    schedule: TreatmentScheduleResponse
    log: TreatmentLogResponse | None
