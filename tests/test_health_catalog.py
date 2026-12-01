import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from postgrest.exceptions import APIError

from app.Health.Catalog.dao.health_catalog_repository import (
    HealthCatalogRepository,
)
from app.Health.Catalog.dto.health_catalog_schema import (
    MedicineCatalogResponse,
    MedicineCatalogListResponse,
    SymptomCatalogResponse,
    SymptomCatalogListResponse,
    VaccineCatalogResponse,
    VaccineCatalogListResponse,
)
from app.Health.Catalog.router.health_catalog_router import router
from app.Health.Catalog.services.health_catalog_service import (
    HealthCatalogService,
)
from app.Health.Catalog.utils.health_catalog_dependencies import (
    get_health_catalog_service,
)
from app.common.dto.page_meta_dto import PageMeta


class HealthCatalogRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.query = Mock()
        for method in ("select", "eq", "or_", "ilike", "order", "range"):
            getattr(self.query, method).return_value = self.query
        self.query.execute.return_value = SimpleNamespace(data=[], count=3)
        self.client = Mock()
        self.client.table.return_value = self.query
        self.repository = HealthCatalogRepository(self.client)

    def test_list_symptoms_filters_species_and_paginates(self) -> None:
        rows, total = self.repository.list_symptoms(2, 2, 5)

        self.assertEqual((rows, total), ([], 3))
        self.client.table.assert_called_once_with("symptom")
        self.query.eq.assert_called_once_with("species.species_id", 2)
        self.query.range.assert_called_once_with(5, 9)
        selection = self.query.select.call_args.args[0]
        self.assertIn("symptom_species!inner", selection)
        self.assertEqual(self.query.select.call_args.kwargs["count"], "exact")

    def test_list_vaccines_includes_general_and_species_specific_rows(self) -> None:
        self.repository.list_vaccines(2, 1, 10)

        self.client.table.assert_called_once_with("vaccine")
        self.query.or_.assert_called_once_with(
            "species_id.is.null,species_id.eq.2"
        )
        self.query.range.assert_called_once_with(0, 9)

    def test_list_medicines_searches_by_name(self) -> None:
        self.repository.list_medicines("ivermectin", 1, 10)

        self.client.table.assert_called_once_with("medicine")
        self.query.ilike.assert_called_once_with("name", "%ivermectin%")
        self.query.range.assert_called_once_with(0, 9)

    def test_out_of_range_page_keeps_exact_total(self) -> None:
        self.query.execute.side_effect = [
            APIError(
                {
                    "message": "Requested range not satisfiable",
                    "code": "PGRST103",
                    "details": "An offset of 10 was requested, but there are only 3 rows.",
                    "hint": None,
                }
            ),
            SimpleNamespace(data=[], count=3),
        ]

        rows, total = self.repository.list_medicines(None, 2, 10)

        self.assertEqual((rows, total), ([], 3))
        self.assertEqual(self.query.execute.call_count, 2)


class HealthCatalogServiceTests(unittest.TestCase):
    def test_list_symptoms_returns_species_flags_and_pagination(self) -> None:
        symptom_id = uuid4()
        species_mapping_id = uuid4()
        now = datetime.now(timezone.utc).isoformat()
        repository = Mock(spec=HealthCatalogRepository)
        repository.list_symptoms.return_value = (
            [
                {
                    "symptom_id": str(symptom_id),
                    "name": "Cough",
                    "name_english": "Cough",
                    "name_filipino": None,
                    "description": None,
                    "updated_at": now,
                    "species": [
                        {
                            "symptom_species_id": str(species_mapping_id),
                            "species_id": 2,
                            "is_serious": True,
                            "is_reportable": False,
                            "updated_at": now,
                        }
                    ],
                }
            ],
            12,
        )

        result = HealthCatalogService(repository).list_symptoms(2, 2, 5)

        self.assertEqual(result.data[0].symptom_id, symptom_id)
        self.assertTrue(result.data[0].species[0].is_serious)
        self.assertEqual(
            result.meta,
            PageMeta(page=2, page_size=5, total=12, total_pages=3),
        )

    def test_list_vaccines_and_medicines_return_paginated_responses(self) -> None:
        repository = Mock(spec=HealthCatalogRepository)
        repository.list_vaccines.return_value = ([], 0)
        repository.list_medicines.return_value = ([], 0)
        service = HealthCatalogService(repository)

        vaccines = service.list_vaccines(1, 1, 10)
        medicines = service.list_medicines("  ", 1, 10)

        self.assertEqual(
            vaccines,
            VaccineCatalogListResponse(
                data=[],
                meta=PageMeta(page=1, page_size=10, total=0, total_pages=0),
            ),
        )
        self.assertEqual(
            medicines,
            MedicineCatalogListResponse(
                data=[],
                meta=PageMeta(page=1, page_size=10, total=0, total_pages=0),
            ),
        )
        repository.list_medicines.assert_called_once_with(None, 1, 10)


class HealthCatalogControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = Mock(spec=HealthCatalogService)
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_health_catalog_service] = (
            lambda: self.service
        )
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()

    def test_list_symptoms_route_returns_paginated_catalog(self) -> None:
        self.service.list_symptoms.return_value = SymptomCatalogListResponse(
            data=[],
            meta=PageMeta(page=2, page_size=5, total=12, total_pages=3),
        )

        response = self.client.get(
            "/me/health/symptoms?species_id=2&page=2&page_size=5"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], [])
        self.assertEqual(response.json()["meta"]["total_pages"], 3)
        self.service.list_symptoms.assert_called_once_with(2, 2, 5)

    def test_list_vaccines_and_medicines_routes(self) -> None:
        meta = PageMeta(page=1, page_size=10, total=0, total_pages=0)
        self.service.list_vaccines.return_value = VaccineCatalogListResponse(
            data=[],
            meta=meta,
        )
        self.service.list_medicines.return_value = MedicineCatalogListResponse(
            data=[],
            meta=meta,
        )

        vaccines = self.client.get("/me/health/vaccines?species_id=2")
        medicines = self.client.get("/me/health/medicines?search=ivermectin")

        self.assertEqual(vaccines.status_code, 200)
        self.assertEqual(medicines.status_code, 200)
        self.service.list_vaccines.assert_called_once_with(2, 1, 10)
        self.service.list_medicines.assert_called_once_with("ivermectin", 1, 10)

    def test_get_catalog_detail_routes(self) -> None:
        now = datetime.now(timezone.utc)
        symptom_id = uuid4()
        vaccine_id = uuid4()
        medicine_id = uuid4()
        self.service.get_symptom.return_value = SymptomCatalogResponse(
            symptom_id=symptom_id,
            name="Cough",
            name_english="Cough",
            name_filipino=None,
            description=None,
            updated_at=now,
            species=[],
        )
        self.service.get_vaccine.return_value = VaccineCatalogResponse(
            vaccine_id=vaccine_id,
            name="Vaccine A",
            name_filipino=None,
            species_id=2,
            description=None,
            updated_at=now,
        )
        self.service.get_medicine.return_value = MedicineCatalogResponse(
            medicine_id=medicine_id,
            name="Medicine A",
            name_filipino=None,
            default_withdrawal_days=5,
            description=None,
            updated_at=now,
        )

        symptom = self.client.get(f"/me/health/symptoms/{symptom_id}")
        vaccine = self.client.get(f"/me/health/vaccines/{vaccine_id}")
        medicine = self.client.get(f"/me/health/medicines/{medicine_id}")

        self.assertEqual(symptom.status_code, 200)
        self.assertEqual(symptom.json()["symptom_id"], str(symptom_id))
        self.assertEqual(vaccine.status_code, 200)
        self.assertEqual(vaccine.json()["vaccine_id"], str(vaccine_id))
        self.assertEqual(medicine.status_code, 200)
        self.assertEqual(medicine.json()["medicine_id"], str(medicine_id))
