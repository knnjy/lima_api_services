from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.FeedAndInventory.FeedStock.dto.feed_stock_schema import Money, PositiveQty

FeedUnit = Literal["kg", "sack"]
class FeedStockBase(BaseModel):
    feed_type_id: UUID
    quantity: PositiveQty
    unit: FeedUnit = "kg"
    total_cost: Money = Decimal("0")
    remarks: str | None = Field(default=None, max_length=500)


class FeedStockCreate(FeedStockBase):

    model_config = ConfigDict(extra="forbid")


class FeedStockUpdate(BaseModel):
    """PATCH body. All fields optional. farm_id and feed_type_id are not changeable."""
    model_config = ConfigDict(extra="forbid")

    quantity: PositiveQty | None = None
    unit: FeedUnit | None = None
    total_cost: Money | None = None
    remarks: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def at_least_one_field(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update.")
        return self
