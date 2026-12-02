from datetime import date

from pydantic import BaseModel

from app.LivestockRegistry.dto.animal_group_detail_response import EventType


class AnimalLifecycleEventCreate(BaseModel):
    event_type: EventType
    event_date: date | None = None
    remarks: str | None = None
