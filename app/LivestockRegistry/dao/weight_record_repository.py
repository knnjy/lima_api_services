import logging

import httpx
from postgrest.exceptions import APIError
from supabase import Client


logger = logging.getLogger(__name__)


class WeightRecordDataAccessError(Exception):
    pass


class WeightRecordRepository:
    def __init__(self, client: Client) -> None:
        self._client = client

    def list_by_animal(
        self,
        animal_id: str,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, object]], int]:
        return self._list("animal_id", animal_id, page, page_size)

    def list_by_animal_group(
        self,
        animal_group_id: str,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, object]], int]:
        return self._list("animal_group_id", animal_group_id, page, page_size)

    def create(self, record_data: dict[str, object]) -> dict[str, object]:
        params = {
            "p_animal_id": record_data.get("animal_id"),
            "p_animal_group_id": record_data.get("animal_group_id"),
            "p_weight_kg": record_data.get("weight_kg"),
            "p_weighed_on": record_data.get("weighed_on"),
            "p_head_count_sampled": record_data.get("head_count_sampled"),
            "p_recorded_by_membership_id": record_data.get(
                "recorded_by_membership_id"
            ),
            "p_remarks": record_data.get("remarks"),
        }
        try:
            response = self._client.rpc("create_weight_record", params).execute()
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Weight-record insert failed")
            raise WeightRecordDataAccessError from exc
        if not response.data:
            raise WeightRecordDataAccessError(
                "Weight-record insert returned no row"
            )
        return response.data[0]

    def _list(
        self,
        target_column: str,
        target_id: str,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, object]], int]:
        offset = (page - 1) * page_size
        try:
            response = (
                self._client.table("weight_record")
                .select("*", count="exact")
                .eq(target_column, target_id)
                .order("weighed_on", desc=True)
                .order("created_at", desc=True)
                .range(offset, offset + page_size - 1)
                .execute()
            )
        except APIError as exc:
            if exc.code == "PGRST103":
                return self._empty_page_with_total(target_column, target_id)
            logger.exception("Weight-record list query failed")
            raise WeightRecordDataAccessError from exc
        except httpx.HTTPError as exc:
            logger.exception("Weight-record list query failed")
            raise WeightRecordDataAccessError from exc
        if response.count is None:
            logger.error("Weight-record list query returned no total count")
            raise WeightRecordDataAccessError(
                "Weight-record list query returned no total count"
            )
        return response.data, response.count

    def _empty_page_with_total(
        self,
        target_column: str,
        target_id: str,
    ) -> tuple[list[dict[str, object]], int]:
        try:
            response = (
                self._client.table("weight_record")
                .select("weight_id", count="exact", head=True)
                .eq(target_column, target_id)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Weight-record count query failed")
            raise WeightRecordDataAccessError from exc
        if response.count is None:
            logger.error("Weight-record count query returned no total count")
            raise WeightRecordDataAccessError(
                "Weight-record count query returned no total count"
            )
        return [], response.count
