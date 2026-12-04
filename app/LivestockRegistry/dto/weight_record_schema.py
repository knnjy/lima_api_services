from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.common.dto.page_meta_dto import PageMeta


class WeightRecordTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    animal_id: UUID | None = None
    animal_group_id: UUID | None = None

    @model_validator(mode="after")
    def validate_single_target(self) -> "WeightRecordTarget":
        if (self.animal_id is None) == (self.animal_group_id is None):
            raise ValueError("Provide exactly one of animal_id or animal_group_id")
        return self


class WeightRecordQuery(WeightRecordTarget):
    pass


class WeightRecordCreate(WeightRecordTarget):
    weight_kg: Decimal = Field(gt=0, max_digits=8, decimal_places=2)
    weighed_on: date | None = None
    head_count_sampled: int | None = Field(default=None, gt=0)
    remarks: str | None = None

    @model_validator(mode="after")
    def validate_weight_record(self) -> "WeightRecordCreate":
        if (
            self.weighed_on is not None
            and self.weighed_on > date.today()
        ):
            raise ValueError("weighed_on cannot be in the future")
        if self.head_count_sampled is not None and self.animal_group_id is None:
            raise ValueError("head_count_sampled is only valid for an animal group")
        return self


class WeightRecordResponse(BaseModel):
    weight_id: UUID
    animal_id: UUID | None = None
    animal_group_id: UUID | None = None
    weight_kg: Decimal
    weighed_on: date
    head_count_sampled: int | None = None
    recorded_by_membership_id: UUID
    remarks: str | None = None
    created_at: datetime


class WeightRecordListResponse(BaseModel):
    data: list[WeightRecordResponse]
    meta: PageMeta
