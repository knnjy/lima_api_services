from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.common.dto.page_meta_dto import PageMeta


class FeedTypeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    feed_type_id: UUID
    farm_id: UUID
    species_id: int | None = None
    name: str
    low_stock_threshold: Decimal = Field(ge=0, decimal_places=2)
    remarks: str | None = None
    created_at: datetime


class FeedTypeListResponse(BaseModel):
    feed_for: str | None = None
    data: list[FeedTypeResponse]
    meta: PageMeta