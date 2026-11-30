import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.Authentication.dependencies import AuthenticatedUser
from app.FeedAndInventory.FeedType.dao.feed_type_repository import (
    FeedTypeRepository,
)
from app.FeedAndInventory.FeedType.dto.feed_type_response_schema import (
    FeedTypeListResponse,
)
from app.FeedAndInventory.FeedType.router.feed_type_router import router
from app.FeedAndInventory.FeedType.services.feed_type_service import (
    FeedTypeFarmAccessDeniedError,
    FeedTypeService,
    FeedTypeSpeciesNotFoundError,
)
from app.FeedAndInventory.FeedType.utils.feed_type_dependencies import (
    get_feed_type_service,
)
from app.common.dao.species_name_repository import SpeciesNameRepository
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    FarmRoleMembership,
    get_authenticated_farm_user,
)
from app.common.dto.page_meta_dto import PageMeta


class FeedTypeRepositoryTests(unittest.TestCase):
    def test_list_by_farm_and_species_filters_and_paginates(self) -> None:
        farm_id = str(uuid4())
        query = Mock()
        for method in ("select", "eq", "order", "range"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(data=[], count=4)
        client = Mock()
        client.table.return_value = query

        result = FeedTypeRepository(client).list_by_farm_and_species(
            farm_id,
            3,
            2,
            2,
        )

        self.assertEqual(result, ([], 4))
        client.table.assert_called_once_with("feed_type")
        self.assertIn(
            unittest.mock.call("farm_id", farm_id),
            query.eq.call_args_list,
        )
        self.assertIn(
            unittest.mock.call("species_id", 3),
            query.eq.call_args_list,
        )
        query.range.assert_called_once_with(2, 3)
        self.assertEqual(query.select.call_args.kwargs["count"], "exact")


class FeedTypeServiceTests(unittest.TestCase):
    def test_list_by_species_sets_feed_for_to_species_name(self) -> None:
        farm_id = uuid4()
        species_id = 3
        feed_type_id = uuid4()
        repository = Mock(spec=FeedTypeRepository)
        repository.list_by_farm_and_species.return_value = (
            [
                {
                    "feed_type_id": str(feed_type_id),
                    "farm_id": str(farm_id),
                    "species_id": species_id,
                    "name": "Starter",
                    "low_stock_threshold": "5.00",
                    "remarks": None,
                    "created_at": "2026-01-01T00:00:00Z",
                }
            ],
            12,
        )
        species_name_repository = Mock(spec=SpeciesNameRepository)
        species_name_repository.get_species_name.return_value = "Cattle"

        result = FeedTypeService(
            repository,
            species_name_repository,
        ).list_by_species(farm_id, species_id, [str(farm_id)], 2, 5)

        self.assertEqual(result.feed_for, "Cattle")
        self.assertEqual(result.data[0].feed_type_id, feed_type_id)
        self.assertEqual(result.data[0].low_stock_threshold, Decimal("5.00"))
        self.assertEqual(
            result.meta,
            PageMeta(page=2, page_size=5, total=12, total_pages=3),
        )

    def test_list_by_species_rejects_farm_without_membership(self) -> None:
        repository = Mock(spec=FeedTypeRepository)
        species_name_repository = Mock(spec=SpeciesNameRepository)

        with self.assertRaises(FeedTypeFarmAccessDeniedError):
            FeedTypeService(
                repository,
                species_name_repository,
            ).list_by_species(uuid4(), 3, [], 1, 10)

        species_name_repository.get_species_name.assert_not_called()
        repository.list_by_farm_and_species.assert_not_called()

    def test_list_by_species_rejects_unknown_species(self) -> None:
        farm_id = uuid4()
        repository = Mock(spec=FeedTypeRepository)
        species_name_repository = Mock(spec=SpeciesNameRepository)
        species_name_repository.get_species_name.return_value = None

        with self.assertRaises(FeedTypeSpeciesNotFoundError):
            FeedTypeService(
                repository,
                species_name_repository,
            ).list_by_species(farm_id, 999, [str(farm_id)], 1, 10)

        repository.list_by_farm_and_species.assert_not_called()


class FeedTypeControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.farm_id = uuid4()
        self.species_id = 3
        self.context = AuthenticatedFarmUser(
            AuthenticatedUser(SimpleNamespace(id=uuid4()), "access-token"),
            [FarmRoleMembership(str(self.farm_id), "1")],
        )
        self.service = Mock(spec=FeedTypeService)
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_authenticated_farm_user] = (
            lambda: self.context
        )
        self.app.dependency_overrides[get_feed_type_service] = lambda: self.service
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()

    def test_list_by_species_returns_feed_type_list(self) -> None:
        self.service.list_by_species.return_value = FeedTypeListResponse(
            feed_for="Cattle",
            data=[],
            meta=PageMeta(page=2, page_size=5, total=12, total_pages=3),
        )

        response = self.client.get(
            f"/me/feed/types/farms/{self.farm_id}/species/{self.species_id}"
            "?page=2&page_size=5"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["feed_for"], "Cattle")
        self.assertEqual(response.json()["data"], [])
        self.assertEqual(response.json()["meta"]["total_pages"], 3)
        self.service.list_by_species.assert_called_once_with(
            self.farm_id,
            self.species_id,
            [str(self.farm_id)],
            2,
            5,
        )
