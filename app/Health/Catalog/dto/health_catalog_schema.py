from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.common.dto.page_meta_dto import PageMeta


class SymptomSpeciesResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symptom_species_id: UUID
    species_id: int
    is_serious: bool
    is_reportable: bool
    updated_at: datetime


class SymptomCatalogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symptom_id: UUID
    name: str
    name_english: str
    name_filipino: str | None
    description: str | None
    updated_at: datetime
    species: list[SymptomSpeciesResponse]


class SymptomCatalogListResponse(BaseModel):
    data: list[SymptomCatalogResponse]
    meta: PageMeta


class VaccineCatalogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    vaccine_id: UUID
    name: str
    name_filipino: str | None
    species_id: int | None
    description: str | None
    updated_at: datetime


class VaccineCatalogListResponse(BaseModel):
    data: list[VaccineCatalogResponse]
    meta: PageMeta


class MedicineCatalogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    medicine_id: UUID
    name: str
    name_filipino: str | None
    default_withdrawal_days: int | None
    description: str | None
    updated_at: datetime


class MedicineCatalogListResponse(BaseModel):
    data: list[MedicineCatalogResponse]
    meta: PageMeta
