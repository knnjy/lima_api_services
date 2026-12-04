import logging

import httpx
from postgrest.exceptions import APIError
from supabase import Client


logger = logging.getLogger(__name__)


class FeedStockDataAccessError(Exception):
    pass


class FeedStockRepository:
    def __init__(self, client: Client) -> None:
        self._client = client

    def list_by_farm(
        self,
        farm_id: str,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, object]], int]:
        offset = (page - 1) * page_size
        try:
            response = (
                self._client.table("feed_stock_balance")
                .select("*", count="exact")
                .eq("farm_id", farm_id)
                .order("feed_stock_id")
                .range(offset, offset + page_size - 1)
                .execute()
            )
        except APIError as exc:
            if exc.code == "PGRST103":
                return self._empty_page_with_total(farm_id)
            logger.exception("Feed-stock list query failed")
            raise FeedStockDataAccessError from exc
        except httpx.HTTPError as exc:
            logger.exception("Feed-stock list query failed")
            raise FeedStockDataAccessError from exc

        if response.count is None:
            logger.error("Feed-stock list query returned no total count")
            raise FeedStockDataAccessError(
                "Feed-stock list query returned no total count"
            )
        return response.data, response.count

    def _empty_page_with_total(
        self,
        farm_id: str,
    ) -> tuple[list[dict[str, object]], int]:
        try:
            response = (
                self._client.table("feed_stock_balance")
                .select("feed_stock_id", count="exact", head=True)
                .eq("farm_id", farm_id)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Feed-stock count query failed")
            raise FeedStockDataAccessError from exc
        if response.count is None:
            logger.error("Feed-stock count query returned no total count")
            raise FeedStockDataAccessError(
                "Feed-stock count query returned no total count"
            )
        return [], response.count
