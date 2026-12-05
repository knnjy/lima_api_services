import unittest
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from postgrest.exceptions import APIError

from app.Authentication.dependencies import AuthenticatedUser
from app.LivestockRegistry.dao.animal_repository import AnimalRepository
from app.LivestockRegistry.dao.lifecycle_event_repository import (
    LifecycleEventConflictError,
    LifecycleEventRepository,
)
from app.LivestockRegistry.dto.animal_lifecycle_event_create import (
    AnimalLifecycleEventCreate,
)
from app.LivestockRegistry.dto.animal_response import (
    AnimalCatalogResponse,
    AnimalDetailsResponse,
    AnimalLifecycleHistoryItem,
    AnimalListResponse,
    VaccinationRecord,
)
from app.LivestockRegistry.dto.species_animal_counts import (
    AnimalSpeciesCountResponse,
    SpeciesAnimalCount,
)
from app.LivestockRegistry.router.animal_router import router
from app.LivestockRegistry.services.animal_service import (
    AnimalLifecycleEventConflictError,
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
    def test_animal_details_include_active_vaccinations_in_latest_order(
        self,
    ) -> None:
        animal_id = str(uuid4())
        farm_id = str(uuid4())
        row = {"animal_id": animal_id, "farm_id": farm_id}
        query = Mock()
        for method in ("select", "eq", "in_", "is_", "order"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(data=[row])
        client = Mock()
        client.table.return_value = query
        repository = AnimalRepository(client)

        self.assertEqual(
            repository.get_details_by_id(animal_id, [farm_id]),
            row,
        )

        selection = query.select.call_args.args[0]
        self.assertIn(
            "vaccination_record!vaccination_record_animal_fk",
            selection,
        )
        self.assertIn(
            unittest.mock.call("vaccinations.deleted_at", "null"),
            query.is_.call_args_list,
        )
        query.order.assert_has_calls(
            [
                unittest.mock.call(
                    "vaccinated_on",
                    desc=True,
                    foreign_table="vaccinations",
                ),
                unittest.mock.call(
                    "vaccination_id",
                    foreign_table="vaccinations",
                ),
            ]
        )

    def test_animal_catalog_is_scoped_to_farm_and_excludes_deleted_animals(
        self,
    ) -> None:
        farm_id = str(uuid4())
        rows = [
            {
                "animal_id": str(uuid4()),
                "species_id": 1,
                "identifier_number": "TAG-1",
                "name": "Bessie",
            }
        ]
        query = Mock()
        for method in ("select", "eq", "is_", "order"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(data=rows)
        client = Mock()
        client.table.return_value = query
        repository = AnimalRepository(client)

        self.assertEqual(repository.catalog_by_farm(farm_id), rows)

        client.table.assert_called_once_with("animal")
        query.select.assert_called_once_with(
            "animal_id,species_id,identifier_number,name"
        )
        query.eq.assert_called_once_with("farm_id", farm_id)
        query.is_.assert_called_once_with("deleted_at", "null")
        query.order.assert_called_once_with("name")

    def test_species_counts_are_scoped_to_farm(self) -> None:
        farm_id = str(uuid4())
        rows = [
            {
                "farm_id": farm_id,
                "species_id": 1,
                "animal_count": 3,
                "total_animal_count": 3,
            }
        ]
        query = Mock()
        for method in ("select", "eq", "order"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(data=rows)
        client = Mock()
        client.table.return_value = query
        repository = AnimalRepository(client)

        self.assertEqual(repository.species_counts_by_farm(farm_id), rows)
        client.table.assert_called_once_with("animal_species_counts")
        query.eq.assert_called_once_with("farm_id", farm_id)

    def test_animal_repository_applies_page_range_and_returns_total(self) -> None:
        farm_id = str(uuid4())
        query = Mock()
        for method in ("select", "in_", "eq", "is_", "order", "range"):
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
        query.is_.assert_called_once_with("deleted_at", "null")
        self.assertEqual(query.select.call_args.kwargs["count"], "exact")

    def test_out_of_range_page_returns_empty_page_and_total(self) -> None:
        farm_id = str(uuid4())
        query = Mock()
        for method in ("select", "in_", "eq", "is_", "order", "range"):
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
                unittest.mock.call("species_id", 1),
                unittest.mock.call("species_id", 1),
            ],
        )
        self.assertEqual(query.is_.call_count, 2)

    def test_delete_soft_deletes_animal(self) -> None:
        animal_id = str(uuid4())
        farm_id = str(uuid4())
        query = Mock()
        for method in ("update", "eq", "in_", "is_", "select"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(
            data=[{"animal_id": animal_id}]
        )
        client = Mock()
        client.table.return_value = query
        repository = AnimalRepository(client)

        self.assertTrue(repository.delete(animal_id, [farm_id]))

        update_data = query.update.call_args.args[0]
        self.assertIsNotNone(datetime.fromisoformat(update_data["deleted_at"]))
        query.is_.assert_called_once_with("deleted_at", "null")
        query.select.assert_called_once_with("animal_id")
        query.delete.assert_not_called()

    def test_create_lifecycle_event_returns_inserted_row(self) -> None:
        event_data = {"animal_id": str(uuid4()), "event_type": "born"}
        inserted_row = {
            "lifecycle_event_id": str(uuid4()),
            **event_data,
        }
        query = Mock()
        query.insert.return_value = query
        query.select.return_value = query
        query.execute.return_value = SimpleNamespace(data=[inserted_row])
        client = Mock()
        client.table.return_value = query
        repository = LifecycleEventRepository(client)

        self.assertEqual(repository.create_for_animal(event_data), inserted_row)
        client.table.assert_called_once_with("lifecycle_event")
        query.insert.assert_called_once_with(event_data)
        query.select.assert_called_once_with("*")

    def test_create_lifecycle_event_maps_terminal_conflict(self) -> None:
        query = Mock()
        query.insert.return_value = query
        query.select.return_value = query
        query.execute.side_effect = APIError(
            {
                "message": "Cannot create lifecycle event after terminal event: died",
                "code": "P0001",
                "details": None,
                "hint": None,
            }
        )
        client = Mock()
        client.table.return_value = query
        repository = LifecycleEventRepository(client)

        with self.assertRaises(LifecycleEventConflictError):
            repository.create_for_animal(
                {"animal_id": str(uuid4()), "event_type": "born"}
            )


class AnimalServiceTests(unittest.TestCase):
    def test_catalog_by_farm_returns_only_requested_animal_fields(self) -> None:
        farm_id = uuid4()
        animal_id = uuid4()
        repository = Mock(spec=AnimalRepository)
        repository.catalog_by_farm.return_value = [
            {
                "animal_id": str(animal_id),
                "species_id": 1,
                "identifier_number": "TAG-1",
                "name": "Bessie",
            }
        ]

        result = AnimalService(
            repository,
            Mock(spec=LifecycleEventRepository),
        ).catalog_by_farm(farm_id, [str(farm_id)])

        self.assertEqual(
            result,
            AnimalCatalogResponse(
                data=[
                    {
                        "animal_id": animal_id,
                        "species_id": 1,
                        "identifier_number": "TAG-1",
                        "name": "Bessie",
                    }
                ]
            ),
        )
        repository.catalog_by_farm.assert_called_once_with(str(farm_id))

    def test_catalog_by_farm_rejects_farms_without_membership(self) -> None:
        repository = Mock(spec=AnimalRepository)

        with self.assertRaises(FarmAccessDeniedError):
            AnimalService(
                repository,
                Mock(spec=LifecycleEventRepository),
            ).catalog_by_farm(uuid4(), [])

        repository.catalog_by_farm.assert_not_called()

    def test_species_counts_returns_per_species_and_total(self) -> None:
        farm_id = uuid4()
        repository = Mock(spec=AnimalRepository)
        repository.species_counts_by_farm.return_value = [
            {
                "species_id": 1,
                "animal_count": 3,
                "total_animal_count": 7,
            },
            {
                "species_id": 3,
                "animal_count": 4,
                "total_animal_count": 7,
            },
        ]

        result = AnimalService(
            repository,
            Mock(spec=LifecycleEventRepository),
        ).get_species_counts(farm_id, [str(farm_id)])

        self.assertEqual(
            result,
            AnimalSpeciesCountResponse(
                data=[
                    SpeciesAnimalCount(species_id=1, animal_count=3),
                    SpeciesAnimalCount(species_id=3, animal_count=4),
                ],
                total_animal_count=7,
            ),
        )
        repository.species_counts_by_farm.assert_called_once_with(str(farm_id))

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
        vaccination_id = uuid4()
        vaccine_id = uuid4()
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
            "vaccinations": [
                {
                    "vaccination_id": str(vaccination_id),
                    "schedule_id": None,
                    "created_by": str(membership_id),
                    "vaccine_id": str(vaccine_id),
                    "vaccinator": "Alex",
                    "dosage_given": "2 ml",
                    "outcome": "Normal",
                    "vaccinated_on": "2025-02-01",
                    "remarks": "No adverse reaction",
                }
            ],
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
        self.assertEqual(
            result.vaccinations[0].vaccination_id,
            vaccination_id,
        )
        self.assertEqual(result.history[0].animal_identifier, "TAG-1")
        self.assertEqual(result.history[0].animal_name, "Bessie")
        lifecycle_event_repository.list_by_animal.assert_called_once_with(
            str(animal_id)
        )

    def test_create_lifecycle_event_records_authenticated_membership(self) -> None:
        animal_id = uuid4()
        farm_id = uuid4()
        membership_id = uuid4()
        event_id = uuid4()
        repository = Mock(spec=AnimalRepository)
        repository.get_by_id.return_value = {
            "animal_id": str(animal_id),
            "farm_id": str(farm_id),
            "identifier_number": "TAG-1",
            "name": "Bessie",
        }
        lifecycle_event_repository = Mock(spec=LifecycleEventRepository)
        lifecycle_event_repository.list_by_animal.return_value = [
            {"event_type": "initial"}
        ]
        lifecycle_event_repository.create_for_animal.return_value = {
            "lifecycle_event_id": str(event_id),
            "event_type": "born",
            "event_date": "2026-01-02",
            "created_at": datetime(2026, 1, 2, tzinfo=timezone.utc).isoformat(),
            "animal_id": str(animal_id),
            "recorded_by_membership_id": str(membership_id),
            "remarks": "Born on farm",
        }

        result = AnimalService(
            repository,
            lifecycle_event_repository,
        ).create_lifecycle_event(
            animal_id,
            AnimalLifecycleEventCreate(
                event_type="born",
                event_date=date(2026, 1, 2),
                remarks="Born on farm",
            ),
            [str(farm_id)],
            {str(farm_id): str(membership_id)},
        )

        self.assertEqual(result.lifecycle_event_id, event_id)
        self.assertEqual(result.animal_identifier, "TAG-1")
        self.assertEqual(result.animal_name, "Bessie")
        lifecycle_event_repository.create_for_animal.assert_called_once_with(
            {
                "farm_id": str(farm_id),
                "animal_id": str(animal_id),
                "recorded_by_membership_id": str(membership_id),
                "event_type": "born",
                "event_date": "2026-01-02",
                "remarks": "Born on farm",
            }
        )

    def test_create_lifecycle_event_rejects_events_after_terminal_event(self) -> None:
        animal_id = uuid4()
        farm_id = uuid4()
        repository = Mock(spec=AnimalRepository)
        repository.get_by_id.return_value = {
            "animal_id": str(animal_id),
            "farm_id": str(farm_id),
        }
        lifecycle_event_repository = Mock(spec=LifecycleEventRepository)
        lifecycle_event_repository.list_by_animal.return_value = [
            {"event_type": "died"}
        ]

        with self.assertRaises(AnimalLifecycleEventConflictError):
            AnimalService(
                repository,
                lifecycle_event_repository,
            ).create_lifecycle_event(
                animal_id,
                AnimalLifecycleEventCreate(event_type="born"),
                [str(farm_id)],
                {str(farm_id): str(uuid4())},
            )

        lifecycle_event_repository.create_for_animal.assert_not_called()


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

    def test_get_species_counts(self) -> None:
        self.service.get_species_counts.return_value = AnimalSpeciesCountResponse(
            data=[SpeciesAnimalCount(species_id=1, animal_count=4)],
            total_animal_count=4,
        )

        response = self.client.get(
            f"/me/animals/{self.farm_id}/species-counts"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], [{"species_id": 1, "animal_count": 4}])
        self.assertEqual(response.json()["total_animal_count"], 4)
        self.service.get_species_counts.assert_called_once_with(
            self.farm_id,
            [str(self.farm_id)],
        )

    def test_catalog_animals_for_farm(self) -> None:
        animal_id = uuid4()
        self.service.catalog_by_farm.return_value = AnimalCatalogResponse(
            data=[
                {
                    "animal_id": animal_id,
                    "species_id": 1,
                    "identifier_number": "TAG-1",
                    "name": "Bessie",
                }
            ]
        )

        response = self.client.get(f"/me/animals/{self.farm_id}/catalog")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "data": [
                    {
                        "animal_id": str(animal_id),
                        "species_id": 1,
                        "identifier_number": "TAG-1",
                        "name": "Bessie",
                    }
                ]
            },
        )
        self.service.catalog_by_farm.assert_called_once_with(
            self.farm_id,
            [str(self.farm_id)],
        )

    def test_catalog_animals_rejects_farm_without_membership(self) -> None:
        self.service.catalog_by_farm.side_effect = FarmAccessDeniedError
        requested_farm_id = uuid4()

        response = self.client.get(
            f"/me/animals/{requested_farm_id}/catalog"
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.json()["detail"],
            "You do not have access to this farm",
        )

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
        vaccination_id = uuid4()
        vaccine_id = uuid4()
        created_by = uuid4()
        self.service.get_animal.return_value = AnimalDetailsResponse(
            farm_name="Farm A",
            data={
                "animal_id": animal_id,
                "farm_id": self.farm_id,
                "sex": "female",
                "current_status": "active",
            },
            vaccinations=[
                VaccinationRecord(
                    vaccination_id=vaccination_id,
                    schedule_id=None,
                    created_by=created_by,
                    vaccine_id=vaccine_id,
                    vaccinator="Alex",
                    dosage_given="2 ml",
                    outcome="Normal",
                    vaccinated_on=date(2026, 12, 4),
                    remarks=None,
                )
            ],
            history=[],
        )

        response = self.client.get(f"/me/animals/id/{animal_id}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["farm_name"], "Farm A")
        self.assertEqual(response.json()["data"]["animal_id"], str(animal_id))
        self.assertEqual(
            response.json()["vaccinations"][0]["vaccination_id"],
            str(vaccination_id),
        )
        self.assertEqual(response.json()["history"], [])
        self.service.get_animal.assert_called_once_with(
            animal_id,
            [str(self.farm_id)],
        )

    def test_create_lifecycle_event(self) -> None:
        animal_id = uuid4()
        membership_id = uuid4()
        self.context = AuthenticatedFarmUser(
            self.context.authenticated_user,
            [
                FarmRoleMembership(
                    str(self.farm_id),
                    "1",
                    str(membership_id),
                )
            ],
        )
        self.service.create_lifecycle_event.return_value = (
            AnimalLifecycleHistoryItem(
                lifecycle_event_id=uuid4(),
                event_type="died",
                event_date=date(2026, 1, 2),
                created_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
                animal_id=animal_id,
                recorded_by_membership_id=membership_id,
                remarks="",
            )
        )

        response = self.client.post(
            f"/me/animals/{animal_id}/lifecycle-events",
            json={"event_type": "died", "event_date": "2026-01-02"},
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["event_type"], "died")
        self.service.create_lifecycle_event.assert_called_once_with(
            animal_id,
            AnimalLifecycleEventCreate(
                event_type="died",
                event_date=date(2026, 1, 2),
            ),
            [str(self.farm_id)],
            {str(self.farm_id): str(membership_id)},
        )

    def test_create_lifecycle_event_rejects_closed_history(self) -> None:
        animal_id = uuid4()
        self.service.create_lifecycle_event.side_effect = (
            AnimalLifecycleEventConflictError(
                "Cannot add lifecycle events after a terminal event"
            )
        )

        response = self.client.post(
            f"/me/animals/{animal_id}/lifecycle-events",
            json={"event_type": "born"},
        )

        self.assertEqual(response.status_code, 409)

