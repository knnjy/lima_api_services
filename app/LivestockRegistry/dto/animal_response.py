
# Request model for creating an animal
from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.Health.Vaccination.dto.vaccination_schema import (
    VaccinationRecordSummary as VaccinationRecord,
)
from app.LivestockRegistry.dto.animal_literal import AnimalSex, AnimalStatus
from app.common.dto.page_meta_dto import PageMeta

class AnimalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    animal_id: UUID
    farm_id: UUID
    species_name: str
    breed_id: int | None = None
    animal_group_id: UUID | None = None
    identifier_number: str | None = None
    name: str | None = None
    sex: AnimalSex
    birth_date: date | None = None
    current_status: AnimalStatus
    remarks: str | None = None
    created_at: datetime
    updated_at: datetime



class AnimalLifecycleHistoryItem(BaseModel):
    lifecycle_event_id: UUID
    event_type: str
    event_date: date                     # when it happened
    created_at: datetime                 # when it was entered
    animal_id: UUID         # set when the event is for an individual in the group
    animal_identifier: str | None = None # tag or ring number
    animal_name: str | None = None
    recorded_by_membership_id: UUID
    remarks: str | None = None

class AnimalDetails(BaseModel):
    animal_id: UUID
    farm_id: UUID
    species_name: str | None = None
    breed_name: str | None = None
    animal_group_name: str | None = None
    identifier_number: str | None = None
    name: str | None = None
    sex: AnimalSex
    birth_date: date | None = None
    current_status: AnimalStatus
    remarks: str | None = None


class AnimalDetailsResponse(BaseModel):
    farm_name: str | None = None
    data: AnimalDetails
    vaccinations: list[VaccinationRecord] | None = None
    history: list[AnimalLifecycleHistoryItem]


class AnimalListResponse(BaseModel):
    data: list[AnimalResponse]
    meta: PageMeta


class AnimalCatalogItem(BaseModel):
    animal_id: UUID
    species_id: int
    identifier_number: str | None = None
    name: str | None = None


class AnimalCatalogResponse(BaseModel):
    data: list[AnimalCatalogItem]


class DeleteAnimalResponse(BaseModel):
    animal_id: UUID
    message: str
    deleted_at: datetime