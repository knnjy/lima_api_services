from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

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
