from fastapi import APIRouter

from app.Health.Catalog.controllers.health_catalog_controller import (
    HealthCatalogController,
)
from app.Health.Catalog.dto.health_catalog_schema import (
    MedicineCatalogListResponse,
    MedicineCatalogResponse,
    SymptomCatalogListResponse,
    SymptomCatalogResponse,
    VaccineCatalogListResponse,
    VaccineCatalogResponse,
)


router = APIRouter(prefix="/me/health", tags=["health-catalog"])
health_catalog_controller = HealthCatalogController()

router.add_api_route(
    "/symptoms",
    health_catalog_controller.list_symptoms,
    methods=["GET"],
    response_model=SymptomCatalogListResponse,
)
router.add_api_route(
    "/symptoms/{symptom_id}",
    health_catalog_controller.get_symptom,
    methods=["GET"],
    response_model=SymptomCatalogResponse,
)
router.add_api_route(
    "/vaccines",
    health_catalog_controller.list_vaccines,
    methods=["GET"],
    response_model=VaccineCatalogListResponse,
)
router.add_api_route(
    "/vaccines/{vaccine_id}",
    health_catalog_controller.get_vaccine,
    methods=["GET"],
    response_model=VaccineCatalogResponse,
)
router.add_api_route(
    "/medicines",
    health_catalog_controller.list_medicines,
    methods=["GET"],
    response_model=MedicineCatalogListResponse,
)
router.add_api_route(
    "/medicines/{medicine_id}",
    health_catalog_controller.get_medicine,
    methods=["GET"],
    response_model=MedicineCatalogResponse,
)
