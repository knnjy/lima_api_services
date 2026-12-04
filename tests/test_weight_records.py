import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from postgrest.exceptions import APIError
from pydantic import ValidationError

from app.Authentication.dependencies import AuthenticatedUser
from app.LivestockRegistry.dao.animal_group_repository import (
    AnimalGroupRepository,
)
from app.LivestockRegistry.dao.animal_repository import AnimalRepository
from app.LivestockRegistry.dao.weight_record_repository import (
    WeightRecordRepository,
)
from app.LivestockRegistry.dto.weight_record_schema import (
    WeightRecordCreate,
    WeightRecordListResponse,
    WeightRecordQuery,
    WeightRecordResponse,
)
from app.LivestockRegistry.router.weight_record_router import router
from app.LivestockRegistry.services.weight_record_service import (
    WeightRecordService,
    WeightRecordTargetNotFoundError,
)
from app.LivestockRegistry.utils.weight_record_dependencies import (
    get_weight_record_service,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    FarmRoleMembership,
    get_authenticated_farm_user,
)
from app.common.dto.page_meta_dto import PageMeta


def weight_record_row(animal_id=None, animal_group_id=None):
    return {
        "weight_id": str(uuid4()),
        "animal_id": str(animal_id) if animal_id else None,
        "animal_group_id": str(animal_group_id) if animal_group_id else None,
        "weight_kg": Decimal("123.45"),
        "weighed_on": date(2026, 1, 2).isoformat(),
        "head_count_sampled": 3 if animal_group_id else None,
        "recorded_by_membership_id": str(uuid4()),
        "remarks": None,
        "created_at": datetime(2026, 1, 2, tzinfo=timezone.utc).isoformat(),
    }


class WeightRecordQueryTests(unittest.TestCase):
    def test_requires_exactly_one_target(self) -> None:
        for payload in ({}, {"animal_id": str(uuid4()), "animal_group_id": str(uuid4())}):
            with self.subTest(payload=payload):
                with self.assertRaises(ValidationError):
                    WeightRecordQuery.model_validate(payload)

    def test_create_validates_group_sample_and_positive_weight(self) -> None:
        with self.assertRaises(ValidationError):
            WeightRecordCreate(
                animal_id=uuid4(),
                weight_kg=Decimal("100"),
                head_count_sampled=2,
            )
        with self.assertRaises(ValidationError):
            WeightRecordCreate(
                animal_group_id=uuid4(),
                weight_kg=Decimal("0"),
            )


class WeightRecordRepositoryTests(unittest.TestCase):
    def test_lists_animal_weights_in_newest_first_order(self) -> None:
        animal_id = str(uuid4())
        query = Mock()
        for method in ("select", "eq", "order", "range"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(
            data=[weight_record_row(animal_id)],
            count=12,
        )
        client = Mock()
        client.table.return_value = query
        repository = WeightRecordRepository(client)

        rows, total_count = repository.list_by_animal(animal_id, 2, 5)

        self.assertEqual(len(rows), 1)
        self.assertEqual(total_count, 12)
        client.table.assert_called_once_with("weight_record")
        query.select.assert_called_once_with("*", count="exact")
        query.eq.assert_called_once_with("animal_id", animal_id)
        query.range.assert_called_once_with(5, 9)
        self.assertEqual(
            query.order.call_args_list,
            [
                unittest.mock.call("weighed_on", desc=True),
                unittest.mock.call("created_at", desc=True),
            ],
        )

    def test_lists_group_weights(self) -> None:
        group_id = str(uuid4())
        query = Mock()
        for method in ("select", "eq", "order", "range"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(
            data=[weight_record_row(animal_group_id=group_id)],
            count=1,
        )
        client = Mock()
        client.table.return_value = query
        repository = WeightRecordRepository(client)

        rows, total_count = repository.list_by_animal_group(group_id, 1, 10)
        self.assertEqual(len(rows), 1)
        self.assertEqual(total_count, 1)
        query.eq.assert_called_once_with("animal_group_id", group_id)

    def test_out_of_range_page_returns_empty_page_and_total(self) -> None:
        animal_id = str(uuid4())
        query = Mock()
        for method in ("select", "eq", "order", "range"):
            getattr(query, method).return_value = query
        query.execute.side_effect = [
            APIError(
                {
                    "message": "Requested range not satisfiable",
                    "code": "PGRST103",
                    "details": "Only 3 records are available.",
                    "hint": None,
                }
            ),
            SimpleNamespace(data=[], count=3),
        ]
        client = Mock()
        client.table.return_value = query
        repository = WeightRecordRepository(client)

        self.assertEqual(
            repository.list_by_animal(animal_id, 2, 5),
            ([], 3),
        )
        self.assertEqual(query.execute.call_count, 2)
        self.assertEqual(
            query.select.call_args_list[-1].args,
            ("weight_id",),
        )
        self.assertEqual(
            query.select.call_args_list[-1].kwargs,
            {"count": "exact", "head": True},
        )

    def test_creates_weight_record_and_returns_inserted_row(self) -> None:
        animal_id = str(uuid4())
        membership_id = str(uuid4())
        record = weight_record_row(animal_id=animal_id)
        query = Mock()
        query.execute.return_value = SimpleNamespace(data=[record])
        client = Mock()
        client.rpc.return_value = query
        repository = WeightRecordRepository(client)

        self.assertEqual(
            repository.create(
                {
                    "animal_id": animal_id,
                    "weight_kg": "123.45",
                    "recorded_by_membership_id": membership_id,
                }
            ),
            record,
        )
        client.rpc.assert_called_once_with(
            "create_weight_record",
            {
                "p_animal_id": animal_id,
                "p_animal_group_id": None,
                "p_weight_kg": "123.45",
                "p_weighed_on": None,
                "p_head_count_sampled": None,
                "p_recorded_by_membership_id": membership_id,
                "p_remarks": None,
            },
        )
        client.table.assert_not_called()


class WeightRecordServiceTests(unittest.TestCase):
    def test_lists_animal_weights_after_checking_farm_access(self) -> None:
        farm_id = str(uuid4())
        animal_id = uuid4()
        animal_repository = Mock(spec=AnimalRepository)
        animal_repository.get_by_id.return_value = {
            "animal_id": str(animal_id),
            "farm_id": farm_id,
        }
        group_repository = Mock(spec=AnimalGroupRepository)
        weight_repository = Mock(spec=WeightRecordRepository)
        weight_repository.list_by_animal.return_value = (
            [weight_record_row(animal_id)],
            12,
        )
        service = WeightRecordService(
            weight_repository,
            animal_repository,
            group_repository,
        )

        result = service.list_records(
            WeightRecordQuery(animal_id=animal_id),
            [farm_id],
            2,
            5,
        )

        self.assertEqual(result.data[0].animal_id, animal_id)
        self.assertEqual(
            result.meta,
            PageMeta(page=2, page_size=5, total=12, total_pages=3),
        )
        animal_repository.get_by_id.assert_called_once_with(
            str(animal_id),
            [farm_id],
        )
        weight_repository.list_by_animal.assert_called_once_with(
            str(animal_id),
            2,
            5,
        )
        group_repository.get_by_id.assert_not_called()

    def test_lists_group_weights_after_checking_farm_access(self) -> None:
        farm_id = str(uuid4())
        group_id = uuid4()
        animal_repository = Mock(spec=AnimalRepository)
        group_repository = Mock(spec=AnimalGroupRepository)
        group_repository.get_by_id.return_value = {
            "animal_group_id": str(group_id),
            "farm_id": farm_id,
        }
        weight_repository = Mock(spec=WeightRecordRepository)
        weight_repository.list_by_animal_group.return_value = (
            [weight_record_row(animal_group_id=group_id)],
            1,
        )
        service = WeightRecordService(
            weight_repository,
            animal_repository,
            group_repository,
        )

        result = service.list_records(
            WeightRecordQuery(animal_group_id=group_id),
            [farm_id],
            1,
            10,
        )

        self.assertEqual(result.data[0].animal_group_id, group_id)
        self.assertEqual(
            result.meta,
            PageMeta(page=1, page_size=10, total=1, total_pages=1),
        )
        group_repository.get_by_id.assert_called_once_with(str(group_id), [farm_id])
        weight_repository.list_by_animal_group.assert_called_once_with(
            str(group_id),
            1,
            10,
        )
        animal_repository.get_by_id.assert_not_called()

    def test_create_uses_target_farm_membership_id(self) -> None:
        farm_id = str(uuid4())
        animal_id = uuid4()
        membership_id = str(uuid4())
        animal_repository = Mock(spec=AnimalRepository)
        animal_repository.get_by_id.return_value = {
            "animal_id": str(animal_id),
            "farm_id": farm_id,
        }
        weight_repository = Mock(spec=WeightRecordRepository)
        weight_repository.create.return_value = weight_record_row(animal_id)
        service = WeightRecordService(
            weight_repository,
            animal_repository,
            Mock(spec=AnimalGroupRepository),
        )
        record = WeightRecordCreate(
            animal_id=animal_id,
            weight_kg=Decimal("123.45"),
            remarks="Morning weighing",
        )

        result = service.create_record(
            record,
            [farm_id],
            {farm_id: membership_id},
        )

        self.assertEqual(result.animal_id, animal_id)
        data = weight_repository.create.call_args.args[0]
        self.assertEqual(data["recorded_by_membership_id"], membership_id)
        self.assertEqual(data["weight_kg"], "123.45")
        self.assertNotIn("weighed_on", data)

    def test_rejects_target_outside_membership(self) -> None:
        animal_id = uuid4()
        animal_repository = Mock(spec=AnimalRepository)
        animal_repository.get_by_id.return_value = None
        weight_repository = Mock(spec=WeightRecordRepository)
        service = WeightRecordService(
            weight_repository,
            animal_repository,
            Mock(spec=AnimalGroupRepository),
        )

        with self.assertRaises(WeightRecordTargetNotFoundError):
            service.list_records(
                WeightRecordQuery(animal_id=animal_id),
                [],
                1,
                10,
            )

        animal_repository.get_by_id.assert_not_called()
        weight_repository.list_by_animal.assert_not_called()


class WeightRecordControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.farm_id = uuid4()
        self.animal_id = uuid4()
        self.context = AuthenticatedFarmUser(
            AuthenticatedUser(SimpleNamespace(id=uuid4()), "access-token"),
            [FarmRoleMembership(str(self.farm_id), "1", str(uuid4()))],
        )
        self.membership_id = self.context.memberships[0].membership_id
        self.service = Mock(spec=WeightRecordService)
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_authenticated_farm_user] = (
            lambda: self.context
        )
        self.app.dependency_overrides[get_weight_record_service] = (
            lambda: self.service
        )
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()

    def test_lists_weights_for_payload_animal(self) -> None:
        self.service.list_records.return_value = WeightRecordListResponse(
            data=[weight_record_row(self.animal_id)],
            meta=PageMeta(page=2, page_size=5, total=1, total_pages=1),
        )

        response = self.client.post(
            "/me/weight-records?page=2&page_size=5",
            json={"animal_id": str(self.animal_id)},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"][0]["animal_id"], str(self.animal_id))
        self.assertEqual(response.json()["data"][0]["weight_kg"], "123.45")
        self.assertEqual(
            response.json()["meta"],
            {"page": 2, "page_size": 5, "total": 1, "total_pages": 1},
        )
        self.service.list_records.assert_called_once_with(
            WeightRecordQuery(animal_id=self.animal_id),
            [str(self.farm_id)],
            2,
            5,
        )

    def test_rejects_payload_with_both_targets(self) -> None:
        response = self.client.post(
            "/me/weight-records",
            json={
                "animal_id": str(self.animal_id),
                "animal_group_id": str(uuid4()),
            },
        )

        self.assertEqual(response.status_code, 422)
        self.service.list_records.assert_not_called()

    def test_creates_weight_record_from_authenticated_membership(self) -> None:
        record = WeightRecordCreate(
            animal_id=self.animal_id,
            weight_kg=Decimal("123.45"),
            remarks="Morning weighing",
        )
        self.service.create_record.return_value = WeightRecordResponse(
            **{
                **weight_record_row(self.animal_id),
                "recorded_by_membership_id": self.membership_id,
            }
        )

        response = self.client.post(
            "/me/weight-records/create",
            json={
                "animal_id": str(self.animal_id),
                "weight_kg": "123.45",
                "remarks": "Morning weighing",
            },
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["animal_id"], str(self.animal_id))
        self.service.create_record.assert_called_once_with(
            record,
            [str(self.farm_id)],
            {str(self.farm_id): self.membership_id},
        )

    def test_create_rejects_animal_sample_count(self) -> None:
        response = self.client.post(
            "/me/weight-records/create",
            json={
                "animal_id": str(self.animal_id),
                "weight_kg": "123.45",
                "head_count_sampled": 2,
            },
        )

        self.assertEqual(response.status_code, 422)
        self.service.create_record.assert_not_called()
