from uuid import UUID

from app.Health.Catalog.dao.health_catalog_repository import (
    HealthCatalogDataAccessError,
    HealthCatalogRepository,
)
from app.Health.Catalog.dto.health_catalog_schema import (
    MedicineCatalogListResponse,
    MedicineCatalogResponse,
    SymptomCatalogListResponse,
    SymptomCatalogResponse,
    VaccineCatalogListResponse,
    VaccineCatalogResponse,
)
from app.common.dto.page_meta_dto import PageMeta


class HealthCatalogUnavailableError(Exception):
    pass


class HealthCatalogItemNotFoundError(Exception):
    pass


class HealthCatalogService:
    def __init__(self, repository: HealthCatalogRepository) -> None:
        self._repository = repository

    def list_symptoms(
        self,
        species_id: int | None,
        page: int,
        page_size: int,
    ) -> SymptomCatalogListResponse:
        try:
            rows, total = self._repository.list_symptoms(
                species_id,
                page,
                page_size,
            )
        except HealthCatalogDataAccessError as exc:
            raise HealthCatalogUnavailableError from exc

        return SymptomCatalogListResponse(
            data=[SymptomCatalogResponse.model_validate(row) for row in rows],
            meta=self._page_meta(page, page_size, total),
        )

    def get_symptom(self, symptom_id: UUID) -> SymptomCatalogResponse:
        try:
            row = self._repository.get_symptom(symptom_id)
        except HealthCatalogDataAccessError as exc:
            raise HealthCatalogUnavailableError from exc
        if row is None:
            raise HealthCatalogItemNotFoundError("Symptom not found")
        return SymptomCatalogResponse.model_validate(row)

    def list_vaccines(
        self,
        species_id: int | None,
        page: int,
        page_size: int,
    ) -> VaccineCatalogListResponse:
        try:
            rows, total = self._repository.list_vaccines(
                species_id,
                page,
                page_size,
            )
        except HealthCatalogDataAccessError as exc:
            raise HealthCatalogUnavailableError from exc

        return VaccineCatalogListResponse(
            data=[VaccineCatalogResponse.model_validate(row) for row in rows],
            meta=self._page_meta(page, page_size, total),
        )

    def get_vaccine(self, vaccine_id: UUID) -> VaccineCatalogResponse:
        try:
            row = self._repository.get_vaccine(vaccine_id)
        except HealthCatalogDataAccessError as exc:
            raise HealthCatalogUnavailableError from exc
        if row is None:
            raise HealthCatalogItemNotFoundError("Vaccine not found")
        return VaccineCatalogResponse.model_validate(row)

    def list_medicines(
        self,
        search: str | None,
        page: int,
        page_size: int,
    ) -> MedicineCatalogListResponse:
        clean_search = search.strip() if search and search.strip() else None
        try:
            rows, total = self._repository.list_medicines(
                clean_search,
                page,
                page_size,
            )
        except HealthCatalogDataAccessError as exc:
            raise HealthCatalogUnavailableError from exc

        return MedicineCatalogListResponse(
            data=[MedicineCatalogResponse.model_validate(row) for row in rows],
            meta=self._page_meta(page, page_size, total),
        )

    def get_medicine(self, medicine_id: UUID) -> MedicineCatalogResponse:
        try:
            row = self._repository.get_medicine(medicine_id)
        except HealthCatalogDataAccessError as exc:
            raise HealthCatalogUnavailableError from exc
        if row is None:
            raise HealthCatalogItemNotFoundError("Medicine not found")
        return MedicineCatalogResponse.model_validate(row)

    @staticmethod
    def _page_meta(page: int, page_size: int, total: int) -> PageMeta:
        return PageMeta(
            page=page,
            page_size=page_size,
            total=total,
            total_pages=(total + page_size - 1) // page_size,
        )
