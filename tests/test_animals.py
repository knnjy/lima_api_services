import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from postgrest.exceptions import APIError

from app.Authentication.dependencies import AuthenticatedUser
from app.LivestockRegistry.dao.animal_repository import AnimalRepository
from app.LivestockRegistry.dao.lifecycle_event_repository import (
    LifecycleEventRepository,
)
from app.LivestockRegistry.dto.animal_response import (
    AnimalDetailsResponse,
    AnimalListResponse,
)
from app.LivestockRegistry.router.animal_router import router
from app.LivestockRegistry.services.animal_service import (
    AnimalService,
    FarmAccessDeniedError,
)
from app.LivestockRegistry.utils.animal_dependencies import get_animal_service
from app.common.dto.page_meta_dto import PageMeta
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    FarmRoleMembership,
    get_authenticated_farm_user,
)


class AnimalRepositoryTests(unittest.TestCase):
    def test_animal_repository_applies_page_range_and_returns_total(self) -> None:
        farm_id = str(uuid4())
        query = Mock()
        for method in ("select", "in_", "eq", "order", "range"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(data=[], count=12)
        client = Mock()
        client.table.return_value = query
        repository = AnimalRepository(client)

        self.assertEqual(
            repository.list_by_farms([farm_id], 1, 2, 5),
            ([], 12),
        )

        client.table.assert_called_once_with("animal")
        query.range.assert_called_once_with(5, 9)
        query.eq.assert_called_once_with("species_id", 1)
        self.assertEqual(query.select.call_args.kwargs["count"], "exact")

    def test_out_of_range_page_returns_empty_page_and_total(self) -> None:
        farm_id = str(uuid4())
        query = Mock()
        for method in ("select", "in_", "eq", "order", "range"):
            getattr(query, method).return_value = query
        query.execute.side_effect = [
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
        client = Mock()
        client.table.return_value = query
        repository = AnimalRepository(client)

        self.assertEqual(
            repository.list_by_farms([farm_id], 1, 2, 10),
            ([], 3),
        )

        self.assertEqual(query.execute.call_count, 2)
        self.assertEqual(
            query.select.call_args_list[-1].args,
            ("animal_id",),
        )
        self.assertEqual(
            query.select.call_args_list[-1].kwargs,
            {"count": "exact", "head": True},
        )
        self.assertEqual(
            query.eq.call_args_list,
            [
                unittest.mock.call("species_id", 2),
                unittest.mock.call("species_id", 2),
            ],
        )


class AnimalServiceTests(unittest.TestCase):
    def test_list_animals_queries_only_the_requested_farm(self) -> None:
        farm_id = uuid4()
        other_farm_id = uuid4()
        timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat()
        repository = Mock(spec=AnimalRepository)
        repository.list_by_farms.return_value = (
            [
                {
                    "animal_id": str(uuid4()),
                    "farm_id": str(farm_id),
                    "species_id": 1,
                    "species": {"species_name": "Cattle"},
                    "breed_id": None,
                    "animal_group_id": None,
                    "identifier_number": None,
                    "name": None,
                    "sex": "unknown",
                    "birth_date": None,
                    "current_status": "active",
                    "remarks": None,
                    "created_at": timestamp,
                    "updated_at": timestamp,
                }
            ],
            12,
        )

        result = AnimalService(
            repository,
            Mock(spec=LifecycleEventRepository),
        ).list_animals(
            farm_id,
            1,
            [str(farm_id), str(other_farm_id)],
            2,
            5,
        )

        self.assertEqual(len(result.data), 1)
        self.assertEqual(result.data[0].species_name, "Cattle")
        self.assertEqual(
            result.meta,
            PageMeta(page=2, page_size=5, total=12, total_pages=3),
        )
        repository.list_by_farms.assert_called_once_with(
            [str(farm_id)],
            1,
            2,
            5,
        )

    def test_list_animals_rejects_farms_without_membership(self) -> None:
        repository = Mock(spec=AnimalRepository)

        with self.assertRaises(FarmAccessDeniedError):
            AnimalService(
                repository,
                Mock(spec=LifecycleEventRepository),
            ).list_animals(uuid4(), 1, [], 1, 10)

        repository.list_by_farms.assert_not_called()

    def test_get_animal_returns_details_and_lifecycle_history(self) -> None:
        animal_id = uuid4()
        farm_id = uuid4()
        membership_id = uuid4()
        repository = Mock(spec=AnimalRepository)
        repository.get_details_by_id.return_value = {
            "animal_id": str(animal_id),
            "farm_id": str(farm_id),
            "species_id": 1,
            "breed_id": 2,
            "animal_group_id": str(uuid4()),
            "identifier_number": "TAG-1",
            "name": "Bessie",
            "sex": "female",
            "birth_date": "2025-01-02",
            "current_status": "active",
            "remarks": None,
            "species": {"species_name": "Cattle"},
            "breed": {"breed_name": "Angus"},
            "animal_group": {"group_name": "Herd A"},
            "farm": {"farm_name": "Farm A"},
        }
        event_row = {
            "lifecycle_event_id": str(uuid4()),
            "event_type": "born",
            "event_date": "2025-01-02",
            "created_at": datetime(2025, 1, 2, tzinfo=timezone.utc).isoformat(),
            "animal_id": str(animal_id),
            "recorded_by_membership_id": str(membership_id),
            "remarks": None,
        }
        lifecycle_event_repository = Mock(spec=LifecycleEventRepository)
        lifecycle_event_repository.list_by_animal.return_value = [event_row]

        result = AnimalService(
            repository,
            lifecycle_event_repository,
        ).get_animal(animal_id, [str(farm_id)])

        self.assertEqual(result.farm_name, "Farm A")
        self.assertEqual(result.data.species_name, "Cattle")
        self.assertEqual(result.data.breed_name, "Angus")
        self.assertEqual(result.data.animal_group_name, "Herd A")
        self.assertEqual(result.history[0].animal_identifier, "TAG-1")
        self.assertEqual(result.history[0].animal_name, "Bessie")
        lifecycle_event_repository.list_by_animal.assert_called_once_with(
            str(animal_id)
        )


class AnimalControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.farm_id = uuid4()
        self.context = AuthenticatedFarmUser(
            AuthenticatedUser(SimpleNamespace(id=uuid4()), "access-token"),
            [FarmRoleMembership(str(self.farm_id), "1")],
        )
        self.service = Mock(spec=AnimalService)
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_authenticated_farm_user] = (
            lambda: self.context
        )
        self.app.dependency_overrides[get_animal_service] = lambda: self.service
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()

    def test_list_animals_for_farm(self) -> None:
        self.service.list_animals.return_value = AnimalListResponse(
            data=[],
            meta=PageMeta(page=2, page_size=5, total=12, total_pages=3),
        )

        response = self.client.get(
            f"/me/animals/{self.farm_id}/species/1?page=2&page_size=5"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], [])
        self.assertEqual(response.json()["meta"]["page"], 2)
        self.assertEqual(response.json()["meta"]["total_pages"], 3)
        self.service.list_animals.assert_called_once_with(
            self.farm_id,
            1,
            [str(self.farm_id)],
            2,
            5,
        )

    def test_list_animals_rejects_farm_without_membership(self) -> None:
        self.service.list_animals.side_effect = FarmAccessDeniedError
        requested_farm_id = uuid4()

        response = self.client.get(
            f"/me/animals/{requested_farm_id}/species/1"
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.json()["detail"],
            "You do not have access to this farm",
        )
        self.service.list_animals.assert_called_once_with(
            requested_farm_id,
            1,
            [str(self.farm_id)],
            1,
            10,
        )

    def test_get_animal_returns_detail_response(self) -> None:
        animal_id = uuid4()
        self.service.get_animal.return_value = AnimalDetailsResponse(
            farm_name="Farm A",
            data={
                "animal_id": animal_id,
                "farm_id": self.farm_id,
                "sex": "female",
                "current_status": "active",
            },
            history=[],
        )

        response = self.client.get(f"/me/animals/id/{animal_id}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["farm_name"], "Farm A")
        self.assertEqual(response.json()["data"]["animal_id"], str(animal_id))
        self.assertEqual(response.json()["history"], [])
        self.service.get_animal.assert_called_once_with(
            animal_id,
            [str(self.farm_id)],
        )

