from uuid import UUID

from fastapi import Depends, HTTPException, Query, status

from app.Health.Catalog.dto.health_catalog_schema import (
    MedicineCatalogListResponse,
    MedicineCatalogResponse,
    SymptomCatalogListResponse,
    SymptomCatalogResponse,
    VaccineCatalogListResponse,
    VaccineCatalogResponse,
)
from app.Health.Catalog.services.health_catalog_service import (
    HealthCatalogItemNotFoundError,
    HealthCatalogService,
    HealthCatalogUnavailableError,
)
from app.Health.Catalog.utils.health_catalog_dependencies import (
    get_health_catalog_service,
)


class HealthCatalogController:
    def list_symptoms(
        self,
        species_id: int | None = Query(default=None, ge=1, le=32767),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=10, ge=1, le=50),
        service: HealthCatalogService = Depends(get_health_catalog_service),
    ) -> SymptomCatalogListResponse:
        try:
            return service.list_symptoms(species_id, page, page_size)
        except HealthCatalogUnavailableError as exc:
            raise self._unavailable_error() from exc

    def get_symptom(
        self,
        symptom_id: UUID,
        service: HealthCatalogService = Depends(get_health_catalog_service),
    ) -> SymptomCatalogResponse:
        try:
            return service.get_symptom(symptom_id)
        except HealthCatalogItemNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        except HealthCatalogUnavailableError as exc:
            raise self._unavailable_error() from exc

    def list_vaccines(
        self,
        species_id: int | None = Query(default=None, ge=1, le=32767),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=10, ge=1, le=50),
        service: HealthCatalogService = Depends(get_health_catalog_service),
    ) -> VaccineCatalogListResponse:
        try:
            return service.list_vaccines(species_id, page, page_size)
        except HealthCatalogUnavailableError as exc:
            raise self._unavailable_error() from exc

    def get_vaccine(
        self,
        vaccine_id: UUID,
        service: HealthCatalogService = Depends(get_health_catalog_service),
    ) -> VaccineCatalogResponse:
        try:
            return service.get_vaccine(vaccine_id)
        except HealthCatalogItemNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        except HealthCatalogUnavailableError as exc:
            raise self._unavailable_error() from exc

    def list_medicines(
        self,
        search: str | None = Query(default=None, max_length=100),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=10, ge=1, le=50),
        service: HealthCatalogService = Depends(get_health_catalog_service),
    ) -> MedicineCatalogListResponse:
        try:
            return service.list_medicines(search, page, page_size)
        except HealthCatalogUnavailableError as exc:
            raise self._unavailable_error() from exc

    def get_medicine(
        self,
        medicine_id: UUID,
        service: HealthCatalogService = Depends(get_health_catalog_service),
    ) -> MedicineCatalogResponse:
        try:
            return service.get_medicine(medicine_id)
        except HealthCatalogItemNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        except HealthCatalogUnavailableError as exc:
            raise self._unavailable_error() from exc

    @staticmethod
    def _unavailable_error() -> HTTPException:
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Health catalog service is unavailable",
        )
