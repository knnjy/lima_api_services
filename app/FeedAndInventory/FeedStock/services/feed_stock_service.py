from uuid import UUID

from app.FeedAndInventory.FeedStock.dao.feed_stock_repository import (
    FeedStockDataAccessError,
    FeedStockRepository,
)
from app.FeedAndInventory.FeedStock.dto.feed_stock_schema import (
    FeedStockBalanceList,
    FeedStockBalanceRead,
)
from app.common.dto.page_meta_dto import PageMeta


class FeedStockUnavailableError(Exception):
    pass


class FeedStockFarmAccessDeniedError(Exception):
    pass


class FeedStockService:
    def __init__(self, repository: FeedStockRepository) -> None:
        self._repository = repository

    def list_feed_stock(
        self,
        farm_id: UUID,
        farm_ids: list[str],
        page: int,
        page_size: int,
    ) -> FeedStockBalanceList:
        if str(farm_id) not in farm_ids:
            raise FeedStockFarmAccessDeniedError

        try:
            rows, total = self._repository.list_by_farm(
                str(farm_id),
                page,
                page_size,
            )
            data = [FeedStockBalanceRead.model_validate(row) for row in rows]
        except FeedStockDataAccessError as exc:
            raise FeedStockUnavailableError from exc

        total_pages = (total + page_size - 1) // page_size
        return FeedStockBalanceList(
            data=data,
            meta=PageMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages,
            ),
        )
