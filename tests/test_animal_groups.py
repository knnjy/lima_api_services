import unittest
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from postgrest.exceptions import APIError

from app.Authentication.dependencies import AuthenticatedUser
from app.Health.Vaccination.dto.vaccination_schema import (
    VaccinationRecordSummary,
)
from app.LivestockRegistry.dao.animal_group_repository import (
    AnimalGroupDataAccessError,
    AnimalGroupRepository,
)
from app.LivestockRegistry.dao.lifecycle_event_repository import (
    LifecycleEventDataAccessError,
    LifecycleEventRepository,
)
from app.LivestockRegistry.dto.animal_group_detail_response import AnimalGroupDetail
from app.LivestockRegistry.dto.animal_group_schema import (
    AnimalGroupCatalogResponse,
    AnimalListResponse,
    AnimalGroupCreate,
    AnimalGroupResponse,
    AnimalGroupUpdate,
)
from app.LivestockRegistry.dto.species_animal_counts import (
    AnimalGroupSpeciesCountResponse,
    SpeciesAnimalGroupCount,
)
from app.LivestockRegistry.router.animal_group_router import router
from app.LivestockRegistry.services.animal_group_service import (
    AnimalGroupFarmAccessDeniedError,
    AnimalGroupNotFoundError,
    AnimalGroupSpeciesNotFoundError,
    AnimalGroupService,
    AnimalGroupUnavailableError,
    InvalidAnimalGroupUpdateError,
)
from app.LivestockRegistry.services.species_service import SpeciesService
from app.LivestockRegistry.services.species_service import SpeciesNotFoundError
from app.LivestockRegistry.utils.animal_group_dependencies import (
    get_animal_group_service,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    FarmRoleMembership,
    get_authenticated_farm_user,
)
from app.common.dto.page_meta_dto import PageMeta


def animal_group_row(animal_group_id, farm_id):
    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat()
    return {
        "animal_group_id": str(animal_group_id),
        "farm_id": str(farm_id),
        "species_id": 1,
        "species_name": "Cattle",
        "species": {"species_name": "Cattle"},
        "breed_id": None,
        "group_name": "Herd A",
        "sex": "mixed",
        "date_established": date(2026, 1, 1).isoformat(),
        "initial_head_count": 10,
        "current_head_count": 10,
        "status": "active",
        "remarks": None,
        "created_at": timestamp,
        "updated_at": timestamp,
    }


class AnimalGroupRepositoryTests(unittest.TestCase):
    def test_group_details_include_active_vaccinations_in_latest_order(
        self,
    ) -> None:
        group_id = str(uuid4())
        farm_id = str(uuid4())
        row = {"animal_group_id": group_id, "farm_id": farm_id}
        query = Mock()
        for method in ("select", "eq", "in_", "is_", "order"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(data=[row])
        client = Mock()
        client.table.return_value = query
        repository = AnimalGroupRepository(client)

        self.assertEqual(
            repository.get_details_by_id(group_id, [farm_id]),
            row,
        )

        client.table.assert_called_once_with("animal_group")
        self.assertIn(
            "vaccination_record!vaccination_record_group_fk",
            query.select.call_args.args[0],
        )
        query.is_.assert_called_once_with("vaccinations.deleted_at", "null")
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

    def test_animal_group_catalog_is_scoped_to_farm(self) -> None:
        farm_id = str(uuid4())
        rows = [
            {
                "animal_group_id": str(uuid4()),
                "species_id": 1,
                "group_name": "Herd A",
            }
        ]
        query = Mock()
        for method in ("select", "eq", "order"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(data=rows)
        client = Mock()
        client.table.return_value = query
        repository = AnimalGroupRepository(client)

        self.assertEqual(repository.catalog_by_farm(farm_id), rows)

        client.table.assert_called_once_with("animal_group")
        query.select.assert_called_once_with(
            "animal_group_id,species_id,group_name"
        )
        query.eq.assert_called_once_with("farm_id", farm_id)
        query.order.assert_called_once_with("group_name")

    def test_species_counts_are_scoped_to_farm(self) -> None:
        farm_id = str(uuid4())
        rows = [
            {
                "farm_id": farm_id,
                "species_id": 1,
                "animal_count": 12,
                "animal_group_count": 2,
                "total_animal_count": 12,
                "total_animal_group_count": 2,
            }
        ]
        query = Mock()
        for method in ("select", "eq", "order"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(data=rows)
        client = Mock()
        client.table.return_value = query
        repository = AnimalGroupRepository(client)

        self.assertEqual(repository.species_counts_by_farm(farm_id), rows)
        client.table.assert_called_once_with("animal_group_species_counts")
        query.eq.assert_called_once_with("farm_id", farm_id)

    def test_crud_queries_use_animal_group_table_and_farm_scope(self) -> None:
        farm_id = str(uuid4())
        group_id = str(uuid4())
        row = animal_group_row(group_id, farm_id)
        query = Mock()
        for method in (
            "select",
            "in_",
            "order",
            "range",
            "eq",
            "insert",
            "update",
            "delete",
        ):
            getattr(query, method).return_value = query
        query.execute.side_effect = [
            SimpleNamespace(data=[row], count=1),
            SimpleNamespace(data=[row]),
            SimpleNamespace(data=[row]),
            SimpleNamespace(data=[row]),
            SimpleNamespace(data=[row]),
        ]
        client = Mock()
        client.table.return_value = query
        repository = AnimalGroupRepository(client)

        self.assertEqual(repository.list_by_farms([farm_id], 1, 10), ([row], 1))
        self.assertEqual(repository.get_by_id(group_id, [farm_id]), row)
        self.assertEqual(repository.create(row), row)
        self.assertEqual(repository.update(group_id, [farm_id], row), row)
        self.assertTrue(repository.delete(group_id, [farm_id]))

        self.assertEqual(client.table.call_count, 5)
        self.assertTrue(all(call.args == ("animal_group",) for call in client.table.call_args_list))
        self.assertIn(unittest.mock.call("farm_id", [farm_id]), query.in_.call_args_list)
        query.range.assert_called_once_with(0, 9)
        self.assertIn(
            unittest.mock.call("animal_group_id", group_id),
            query.eq.call_args_list,
        )

    def test_update_logs_database_error_before_wrapping_it(self) -> None:
        query = Mock()
        for method in ("update", "eq", "in_", "select"):
            getattr(query, method).return_value = query
        query.execute.side_effect = APIError(
            {
                "message": "Lifecycle-event trigger failed",
                "code": "42501",
                "details": None,
                "hint": None,
            }
        )
        client = Mock()
        client.table.return_value = query
        repository = AnimalGroupRepository(client)

        with self.assertLogs(
            "app.LivestockRegistry.dao.animal_group_repository",
            level="ERROR",
        ) as captured_logs:
            with self.assertRaises(AnimalGroupDataAccessError):
                repository.update(
                    str(uuid4()),
                    [str(uuid4())],
                    {"current_head_count": 35},
                )

        self.assertIn("Animal-group update query failed", captured_logs.output[0])

    def test_list_by_animal_group_queries_events_in_chronological_order(self) -> None:
        group_id = str(uuid4())
        rows = [{"lifecycle_event_id": str(uuid4())}]
        query = Mock()
        for method in ("select", "eq", "order"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(data=rows)
        client = Mock()
        client.table.return_value = query
        repository = LifecycleEventRepository(client)

        self.assertEqual(repository.list_by_animal_group(group_id), rows)

        client.table.assert_called_once_with("lifecycle_event")
        query.eq.assert_called_once_with("animal_group_id", group_id)
        self.assertEqual(
            query.order.call_args_list,
            [unittest.mock.call("event_date"), unittest.mock.call("created_at")],
        )

    def test_out_of_range_animal_group_page_returns_empty_page_and_total(self) -> None:
        farm_id = str(uuid4())
        query = Mock()
        for method in ("select", "in_", "order", "range"):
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
        repository = AnimalGroupRepository(client)

        self.assertEqual(repository.list_by_farms([farm_id], 2, 10), ([], 3))


class AnimalGroupServiceTests(unittest.TestCase):
    def test_catalog_by_farm_returns_group_id_and_name(self) -> None:
        farm_id = uuid4()
        animal_group_id = uuid4()
        repository = Mock(spec=AnimalGroupRepository)
        repository.catalog_by_farm.return_value = [
            {
                "animal_group_id": str(animal_group_id),
                "species_id": 1,
                "group_name": "Herd A",
            }
        ]

        result = AnimalGroupService(
            repository,
            Mock(spec=SpeciesService),
            Mock(spec=LifecycleEventRepository),
        ).catalog_by_farm(farm_id, [str(farm_id)])

        self.assertEqual(
            result,
            AnimalGroupCatalogResponse(
                data=[
                    {
                        "animal_group_id": animal_group_id,
                        "species_id": 1,
                        "group_name": "Herd A",
                    }
                ]
            ),
        )
        repository.catalog_by_farm.assert_called_once_with(str(farm_id))

    def test_catalog_by_farm_rejects_farms_without_membership(self) -> None:
        repository = Mock(spec=AnimalGroupRepository)

        with self.assertRaises(AnimalGroupFarmAccessDeniedError):
            AnimalGroupService(
                repository,
                Mock(spec=SpeciesService),
                Mock(spec=LifecycleEventRepository),
            ).catalog_by_farm(uuid4(), [])

        repository.catalog_by_farm.assert_not_called()

    def test_species_counts_returns_per_species_and_overall_totals(self) -> None:
        farm_id = uuid4()
        repository = Mock(spec=AnimalGroupRepository)
        repository.species_counts_by_farm.return_value = [
            {
                "species_id": 1,
                "animal_count": 12,
                "animal_group_count": 2,
                "total_animal_count": 12,
                "total_animal_group_count": 2,
            }
        ]

        result = AnimalGroupService(
            repository,
            Mock(spec=SpeciesService),
            Mock(spec=LifecycleEventRepository),
        ).get_species_counts(farm_id, [str(farm_id)])

        self.assertEqual(
            result,
            AnimalGroupSpeciesCountResponse(
                data=[
                    SpeciesAnimalGroupCount(
                        species_id=1,
                        animal_count=12,
                        animal_group_count=2,
                    )
                ],
                total_animal_count=12,
                total_animal_group_count=2,
            ),
        )
        repository.species_counts_by_farm.assert_called_once_with(str(farm_id))

    def test_list_animal_groups_queries_only_the_requested_farm(self) -> None:
        farm_id = uuid4()
        other_farm_id = uuid4()
        repository = Mock(spec=AnimalGroupRepository)
        repository.list_by_farms.return_value = (
            [animal_group_row(uuid4(), farm_id)],
            12,
        )

        result = AnimalGroupService(
            repository,
            Mock(spec=SpeciesService),
            Mock(spec=LifecycleEventRepository),
        ).list_animal_groups(
            farm_id,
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
        repository.list_by_farms.assert_called_once_with([str(farm_id)], 2, 5)

    def test_list_animal_groups_rejects_farms_without_membership(self) -> None:
        repository = Mock(spec=AnimalGroupRepository)

        with self.assertRaises(AnimalGroupFarmAccessDeniedError):
            AnimalGroupService(
                repository,
                Mock(spec=SpeciesService),
                Mock(spec=LifecycleEventRepository),
            ).list_animal_groups(uuid4(), [], 1, 10)

        repository.list_by_farms.assert_not_called()

    def test_create_rejects_farms_without_membership(self) -> None:
        animal_group = AnimalGroupCreate(
            farm_id=uuid4(),
            species_id=1,
            group_name="Herd A",
            initial_head_count=10,
            current_head_count=10,
        )
        repository = Mock(spec=AnimalGroupRepository)
        species_service = Mock(spec=SpeciesService)

        with self.assertRaises(AnimalGroupFarmAccessDeniedError):
            AnimalGroupService(
                repository,
                species_service,
                Mock(spec=LifecycleEventRepository),
            ).create_animal_group(
                animal_group,
                [],
            )

        repository.create.assert_not_called()
        species_service.get_species.assert_not_called()

    def test_create_rejects_missing_species(self) -> None:
        farm_id = uuid4()
        animal_group = AnimalGroupCreate(
            farm_id=farm_id,
            species_id=999,
            group_name="Herd A",
            initial_head_count=10,
            current_head_count=10,
        )
        repository = Mock(spec=AnimalGroupRepository)
        species_service = Mock(spec=SpeciesService)
        species_service.get_species.side_effect = SpeciesNotFoundError

        with self.assertRaises(AnimalGroupSpeciesNotFoundError):
            AnimalGroupService(
                repository,
                species_service,
                Mock(spec=LifecycleEventRepository),
            ).create_animal_group(
                animal_group,
                [str(farm_id)],
            )

        species_service.get_species.assert_called_once_with(999)
        repository.create.assert_not_called()

    def test_update_requires_a_field(self) -> None:
        farm_id = uuid4()
        group_id = uuid4()
        repository = Mock(spec=AnimalGroupRepository)
        repository.get_by_id.return_value = animal_group_row(group_id, farm_id)

        with self.assertRaisesRegex(
            InvalidAnimalGroupUpdateError,
            "Provide at least one field",
        ):
            AnimalGroupService(
                repository,
                Mock(spec=SpeciesService),
                Mock(spec=LifecycleEventRepository),
            ).update_animal_group(
                group_id,
                AnimalGroupUpdate(),
                [str(farm_id)],
            )

        repository.update.assert_not_called()

    def test_get_rejects_group_outside_membership(self) -> None:
        repository = Mock(spec=AnimalGroupRepository)
        repository.get_details_by_id.return_value = None

        with self.assertRaises(AnimalGroupNotFoundError):
            AnimalGroupService(
                repository,
                Mock(spec=SpeciesService),
                Mock(spec=LifecycleEventRepository),
            ).get_animal_group(uuid4(), [])

        repository.get_details_by_id.assert_not_called()

    def test_get_returns_group_and_lifecycle_history(self) -> None:
        farm_id = uuid4()
        group_id = uuid4()
        event_id = uuid4()
        timestamp = datetime(2026, 1, 2, tzinfo=timezone.utc).isoformat()
        event_row = {
            "lifecycle_event_id": str(event_id),
            "event_type": "born",
            "event_date": "2026-01-02",
            "created_at": timestamp,
            "head_count_affected": 2,
            "signed_change": 2,
            "head_count_after": 12,
            "recorded_by_membership_id": str(uuid4()),
            "remarks": None,
        }
        repository = Mock(spec=AnimalGroupRepository)
        row = animal_group_row(group_id, farm_id)
        vaccination_id = uuid4()
        vaccine_id = uuid4()
        created_by = uuid4()
        row["vaccinations"] = [
            {
                "vaccination_id": str(vaccination_id),
                "schedule_id": None,
                "created_by": str(created_by),
                "vaccine_id": str(vaccine_id),
                "vaccinator": "Alex",
                "dosage_given": "2 ml",
                "outcome": "Normal",
                "vaccinated_on": "2026-01-02",
                "remarks": None,
            }
        ]
        repository.get_details_by_id.return_value = row
        lifecycle_event_repository = Mock(spec=LifecycleEventRepository)
        lifecycle_event_repository.list_by_animal_group.return_value = [event_row]

        result = AnimalGroupService(
            repository,
            Mock(spec=SpeciesService),
            lifecycle_event_repository,
        ).get_animal_group(group_id, [str(farm_id)])

        self.assertEqual(result.data.animal_group_id, group_id)
        self.assertEqual(
            result.vaccinations[0].vaccination_id,
            vaccination_id,
        )
        self.assertEqual(len(result.history), 1)
        self.assertEqual(result.history[0].lifecycle_event_id, event_id)
        self.assertEqual(result.history_total, 1)
        repository.get_details_by_id.assert_called_once_with(
            str(group_id),
            [str(farm_id)],
        )
        lifecycle_event_repository.list_by_animal_group.assert_called_once_with(
            str(group_id)
        )

    def test_get_maps_lifecycle_event_data_access_failure(self) -> None:
        farm_id = uuid4()
        group_id = uuid4()
        repository = Mock(spec=AnimalGroupRepository)
        repository.get_details_by_id.return_value = {
            **animal_group_row(group_id, farm_id),
            "vaccinations": [],
        }
        lifecycle_event_repository = Mock(spec=LifecycleEventRepository)
        lifecycle_event_repository.list_by_animal_group.side_effect = (
            LifecycleEventDataAccessError("database unavailable")
        )

        with self.assertRaises(AnimalGroupUnavailableError):
            AnimalGroupService(
                repository,
                Mock(spec=SpeciesService),
                lifecycle_event_repository,
            ).get_animal_group(group_id, [str(farm_id)])


class AnimalGroupControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.farm_id = uuid4()
        self.group_id = uuid4()
        self.context = AuthenticatedFarmUser(
            AuthenticatedUser(SimpleNamespace(id=uuid4()), "access-token"),
            [FarmRoleMembership(str(self.farm_id), "1")],
        )
        self.service = Mock(spec=AnimalGroupService)
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_authenticated_farm_user] = (
            lambda: self.context
        )
        self.app.dependency_overrides[get_animal_group_service] = (
            lambda: self.service
        )
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()

    def test_get_species_counts(self) -> None:
        self.service.get_species_counts.return_value = (
            AnimalGroupSpeciesCountResponse(
                data=[
                    SpeciesAnimalGroupCount(
                        species_id=1,
                        animal_count=12,
                        animal_group_count=2,
                    )
                ],
                total_animal_count=12,
                total_animal_group_count=2,
            )
        )

        response = self.client.get(
            f"/me/animal-groups/{self.farm_id}/species-counts"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total_animal_count"], 12)
        self.assertEqual(response.json()["total_animal_group_count"], 2)
        self.service.get_species_counts.assert_called_once_with(
            self.farm_id,
            [str(self.farm_id)],
        )

    def test_catalog_animal_groups_for_farm(self) -> None:
        self.service.catalog_by_farm.return_value = AnimalGroupCatalogResponse(
            data=[
                {
                    "animal_group_id": self.group_id,
                    "species_id": 1,
                    "group_name": "Herd A",
                }
            ]
        )

        response = self.client.get(
            f"/me/animal-groups/{self.farm_id}/catalog"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "data": [
                    {
                        "animal_group_id": str(self.group_id),
                        "species_id": 1,
                        "group_name": "Herd A",
                    }
                ]
            },
        )
        self.service.catalog_by_farm.assert_called_once_with(
            self.farm_id,
            [str(self.farm_id)],
        )

    def test_catalog_animal_groups_rejects_farm_without_membership(self) -> None:
        self.service.catalog_by_farm.side_effect = (
            AnimalGroupFarmAccessDeniedError
        )
        requested_farm_id = uuid4()

        response = self.client.get(
            f"/me/animal-groups/{requested_farm_id}/catalog"
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.json()["detail"],
            "You do not have access to this farm",
        )

    def test_list_animal_groups(self) -> None:
        self.service.list_animal_groups.return_value = AnimalListResponse(
            data=[],
            meta=PageMeta(page=2, page_size=5, total=12, total_pages=3),
        )

        response = self.client.get(
            f"/me/animal-groups/{self.farm_id}?page=2&page_size=5",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], [])
        self.assertEqual(response.json()["meta"]["page"], 2)
        self.assertEqual(response.json()["meta"]["total_pages"], 3)
        self.service.list_animal_groups.assert_called_once_with(
            self.farm_id,
            [str(self.farm_id)],
            2,
            5,
        )

    def test_list_animal_groups_rejects_farm_without_membership(self) -> None:
        requested_farm_id = uuid4()
        self.service.list_animal_groups.side_effect = AnimalGroupFarmAccessDeniedError

        response = self.client.get(
            f"/me/animal-groups/{requested_farm_id}",
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.json()["detail"],
            "You do not have access to this farm",
        )
        self.service.list_animal_groups.assert_called_once_with(
            requested_farm_id,
            [str(self.farm_id)],
            1,
            10,
        )

    def test_create_animal_group(self) -> None:
        row = animal_group_row(self.group_id, self.farm_id)
        self.service.create_animal_group.return_value = AnimalGroupResponse.model_validate(row)

        response = self.client.post(
            "/me/animal-groups",
            json={
                "farm_id": str(self.farm_id),
                "species_id": 1,
                "group_name": "Herd A",
                "initial_head_count": 10,
                "current_head_count": 10,
            },
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["animal_group_id"], str(self.group_id))
        self.assertEqual(
            self.service.create_animal_group.call_args.args[1],
            [str(self.farm_id)],
        )

    def test_get_animal_group(self) -> None:
        row = animal_group_row(self.group_id, self.farm_id)
        vaccination_id = uuid4()
        self.service.get_animal_group.return_value = AnimalGroupDetail(
            data=AnimalGroupResponse.model_validate(row),
            vaccinations=[
                VaccinationRecordSummary(
                    vaccination_id=vaccination_id,
                    schedule_id=None,
                    created_by=uuid4(),
                    vaccine_id=uuid4(),
                    vaccinator="Alex",
                    dosage_given="2 ml",
                    outcome="Normal",
                    vaccinated_on=date(2026, 12, 4),
                    remarks=None,
                )
            ],
            history=[],
            history_total=0,
        )

        response = self.client.get(f"/me/animal-groups/id/{self.group_id}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["animal_group_id"], str(self.group_id))
        self.assertEqual(
            response.json()["vaccinations"][0]["vaccination_id"],
            str(vaccination_id),
        )
        self.assertEqual(response.json()["history"], [])
        self.assertEqual(response.json()["history_total"], 0)

    def test_update_animal_group(self) -> None:
        row = animal_group_row(self.group_id, self.farm_id)
        self.service.update_animal_group.return_value = AnimalGroupResponse.model_validate(row)

        response = self.client.patch(
            f"/me/animal-groups/{self.group_id}",
            json={"group_name": "Updated herd"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            self.service.update_animal_group.call_args.args[2],
            [str(self.farm_id)],
        )

    def test_delete_animal_group(self) -> None:
        response = self.client.delete(f"/me/animal-groups/{self.group_id}")

        self.assertEqual(response.status_code, 204)
        self.service.delete_animal_group.assert_called_once_with(
            self.group_id,
            [str(self.farm_id)],
        )
