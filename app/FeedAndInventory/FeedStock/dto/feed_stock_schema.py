# app/schemas/feed_stock.py
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.common.dto.page_meta_dto import PageMeta

FeedUnit = Literal["kg", "sack"]

# numeric(12,2)
Money = Annotated[Decimal, Field(max_digits=12, decimal_places=2, ge=0)]
PositiveQty = Annotated[Decimal, Field(max_digits=12, decimal_places=2, gt=0)]


class FeedStockBalanceRead(BaseModel):
    """Row from the feed_stock_balance view."""
    model_config = ConfigDict(from_attributes=True)

    feed_stock_id: UUID
    farm_name: str
    feed_type_name: str
    unit: FeedUnit
    quantity_received: Decimal
    quantity_remaining: Decimal

class FeedStockBalanceList(BaseModel):
    """List of feed stock balances for a farm."""
    data: list[FeedStockBalanceRead]
    meta: PageMeta