import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from postgrest.exceptions import APIError

from app.Authentication.dependencies import AuthenticatedUser
from app.FeedAndInventory.FeedStock.dao.feed_stock_repository import (
    FeedStockRepository,
)
from app.FeedAndInventory.FeedStock.dto.feed_stock_schema import (
    FeedStockBalanceList,
)
from app.FeedAndInventory.FeedStock.router.feed__stock_router import router
from app.FeedAndInventory.FeedStock.services.feed_stock_service import (
    FeedStockFarmAccessDeniedError,
    FeedStockService,
)
from app.FeedAndInventory.FeedStock.utils.feed_stock_dependencies import (
    get_feed_stock_service,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    FarmRoleMembership,
    get_authenticated_farm_user,
)
from app.common.dto.page_meta_dto import PageMeta


class FeedStockRepositoryTests(unittest.TestCase):
    def test_list_by_farm_applies_pagination_and_exact_count(self) -> None:
        farm_id = str(uuid4())
        query = Mock()
        for method in ("select", "eq", "order", "range"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(data=[], count=3)
        client = Mock()
        client.table.return_value = query
        repository = FeedStockRepository(client)

        self.assertEqual(repository.list_by_farm(farm_id, 2, 10), ([], 3))

        client.table.assert_called_once_with("feed_stock_balance")
        query.eq.assert_called_once_with("farm_id", farm_id)
        query.range.assert_called_once_with(10, 19)
        self.assertEqual(query.select.call_args.kwargs["count"], "exact")

    def test_out_of_range_page_returns_empty_page_and_total(self) -> None:
        farm_id = str(uuid4())
        query = Mock()
        for method in ("select", "eq", "order", "range"):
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

        self.assertEqual(
            FeedStockRepository(client).list_by_farm(farm_id, 2, 10),
            ([], 3),
        )


class FeedStockServiceTests(unittest.TestCase):
    def test_list_feed_stock_returns_balance_data_and_page_meta(self) -> None:
        farm_id = uuid4()
        feed_stock_id = uuid4()
        repository = Mock(spec=FeedStockRepository)
        repository.list_by_farm.return_value = (
            [
                {
                    "feed_stock_id": str(feed_stock_id),
                    "farm_name": "Farm A",
                    "feed_type_name": "Corn",
                    "unit": "kg",
                    "quantity_received": "25.00",
                    "quantity_remaining": "18.50",
                }
            ],
            12,
        )

        result = FeedStockService(repository).list_feed_stock(
            farm_id,
            [str(farm_id)],
            2,
            5,
        )

        self.assertEqual(result.data[0].feed_stock_id, feed_stock_id)
        self.assertEqual(result.data[0].quantity_remaining, 18.5)
        self.assertEqual(
            result.meta,
            PageMeta(page=2, page_size=5, total=12, total_pages=3),
        )

    def test_list_feed_stock_checks_farm_membership(self) -> None:
        repository = Mock(spec=FeedStockRepository)

        with self.assertRaises(FeedStockFarmAccessDeniedError):
            FeedStockService(repository).list_feed_stock(
                uuid4(),
                [],
                1,
                10,
            )

        repository.list_by_farm.assert_not_called()


class FeedStockControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.farm_id = uuid4()
        self.context = AuthenticatedFarmUser(
            AuthenticatedUser(SimpleNamespace(id=uuid4()), "access-token"),
            [FarmRoleMembership(str(self.farm_id), "1")],
        )
        self.service = Mock(spec=FeedStockService)
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_authenticated_farm_user] = (
            lambda: self.context
        )
        self.app.dependency_overrides[get_feed_stock_service] = lambda: self.service
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()

    def test_list_feed_stock_returns_paginated_balances(self) -> None:
        self.service.list_feed_stock.return_value = FeedStockBalanceList(
            data=[],
            meta=PageMeta(page=2, page_size=5, total=12, total_pages=3),
        )

        response = self.client.get(
            f"/me/feed/stock/farms/{self.farm_id}/feed-stock"
            "?page=2&page_size=5"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], [])
        self.assertEqual(response.json()["meta"]["total_pages"], 3)
        self.service.list_feed_stock.assert_called_once_with(
            self.farm_id,
            [str(self.farm_id)],
            2,
            5,
        )
