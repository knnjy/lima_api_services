from datetime import date, datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel

from app.Health.Vaccination.dto.vaccination_schema import (
    VaccinationRecordSummary,
)
from app.LivestockRegistry.dto.animal_group_schema import AnimalGroupResponse

EventType = Literal[
    "initial", "born", "purchased", "sold", "died", "harvested",
    "culled", "lost", "correction_increase", "correction_decrease",
]

class LifecycleHistoryItem(BaseModel):
    lifecycle_event_id: UUID
    event_type: EventType
    event_date: date                     # when it happened
    created_at: datetime                 # when it was entered
    head_count_affected: int | None           # always positive
    signed_change: int | None                # +50, -2, ...
    head_count_after: int                # running total after this event
    animal_id: UUID | None = None        # set when the event is for an individual in the group
    animal_identifier: str | None = None # tag or ring number
    animal_name: str | None = None
    recorded_by_membership_id: UUID
    remarks: str | None = None

class AnimalGroupDetail(BaseModel):
    data: AnimalGroupResponse
    vaccinations: list[VaccinationRecordSummary] | None = None
    history: list[LifecycleHistoryItem] 
    history_total: int                 