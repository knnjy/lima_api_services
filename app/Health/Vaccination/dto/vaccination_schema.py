from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.common.dto.page_meta_dto import PageMeta


VaccinationScheduleStatus = Literal["pending", "done", "skipped"]


class VaccinationScheduleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    animal_id: UUID | None = None
    animal_group_id: UUID | None = None
    vaccine_id: UUID
    dosage: str | None = None
    due_date: date
    interval_days: int | None = Field(default=None, gt=0)
    remarks: str | None = None

    @model_validator(mode="after")
    def validate_single_target(self) -> "VaccinationScheduleCreate":
        if (self.animal_id is None) == (self.animal_group_id is None):
            raise ValueError("Provide exactly one of animal_id or animal_group_id")
        return self


class VaccinationScheduleStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: VaccinationScheduleStatus
    head_count_vaccinated: int | None = Field(default=None, gt=0)
    vaccinated_on: date | None = None
    vaccinator: str | None = None
    outcome: str | None = None
    remarks: str | None = None

    @model_validator(mode="after")
    def validate_record_details(self) -> "VaccinationScheduleStatusUpdate":
        if self.status != "done" and any(
            value is not None
            for value in (
                self.head_count_vaccinated,
                self.vaccinated_on,
                self.vaccinator,
                self.outcome,
                self.remarks,
            )
        ):
            raise ValueError(
                "Vaccination record details are only valid when status is done"
            )
        return self


class VaccinationRecordCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    animal_id: UUID | None = None
    animal_group_id: UUID | None = None
    schedule_id: UUID | None = None
    vaccine_id: UUID
    vaccinator: str | None = None
    dosage_given: str | None = None
    outcome: str | None = None
    head_count_vaccinated: int = Field(default=1, gt=0)
    vaccinated_on: date | None = None
    remarks: str | None = None

    @model_validator(mode="after")
    def validate_single_target(self) -> "VaccinationRecordCreate":
        if (self.animal_id is None) == (self.animal_group_id is None):
            raise ValueError("Provide exactly one of animal_id or animal_group_id")
        return self


class VaccinationScheduleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    schedule_id: UUID
    farm_id: UUID
    animal_id: UUID | None
    animal_group_id: UUID | None
    created_by: UUID
    vaccine_id: UUID
    dosage: str | None
    due_date: date
    interval_days: int | None = Field(default=None, gt=0)
    status: VaccinationScheduleStatus
    remarks: str | None
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


class VaccinationScheduleListResponse(BaseModel):
    data: list[VaccinationScheduleResponse]
    meta: PageMeta


class VaccinationRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    vaccination_id: UUID
    farm_id: UUID
    schedule_id: UUID | None
    animal_id: UUID | None
    animal_group_id: UUID | None
    created_by: UUID
    vaccine_id: UUID
    vaccinator: str | None
    dosage_given: str | None
    outcome: str | None
    head_count_vaccinated: int = Field(gt=0)
    vaccinated_on: date
    remarks: str | None
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


class VaccinationRecordSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    vaccination_id: UUID
    schedule_id: UUID | None
    created_by: UUID
    vaccine_id: UUID
    vaccinator: str | None
    dosage_given: str | None
    outcome: str | None
    vaccinated_on: date
    remarks: str | None


class VaccinationRecordListResponse(BaseModel):
    data: list[VaccinationRecordResponse]
    meta: PageMeta


class VaccinationScheduleStatusUpdateResponse(BaseModel):
    schedule: VaccinationScheduleResponse
    record: VaccinationRecordResponse | None
