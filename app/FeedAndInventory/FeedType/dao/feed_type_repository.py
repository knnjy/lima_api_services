import logging

import httpx
from postgrest.exceptions import APIError
from supabase import Client


logger = logging.getLogger(__name__)


class FeedTypeDataAccessError(Exception):
    pass


class FeedTypeRepository:
    def __init__(self, client: Client) -> None:
        self._client = client

    def list_by_farm_and_species(
        self,
        farm_id: str,
        species_id: int,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, object]], int]:
        offset = (page - 1) * page_size
        try:
            response = (
                self._client.table("feed_type")
                .select("*", count="exact")
                .eq("farm_id", farm_id)
                .eq("species_id", species_id)
                .order("name")
                .order("feed_type_id")
                .range(offset, offset + page_size - 1)
                .execute()
            )
        except APIError as exc:
            if exc.code == "PGRST103":
                return self._empty_page_with_total(farm_id, species_id)
            logger.exception("Feed-type list query failed")
            raise FeedTypeDataAccessError from exc
        except httpx.HTTPError as exc:
            logger.exception("Feed-type list query failed")
            raise FeedTypeDataAccessError from exc

        if response.count is None:
            logger.error("Feed-type list query returned no total count")
            raise FeedTypeDataAccessError(
                "Feed-type list query returned no total count"
            )
        return response.data, response.count

    def _empty_page_with_total(
        self,
        farm_id: str,
        species_id: int,
    ) -> tuple[list[dict[str, object]], int]:
        try:
            response = (
                self._client.table("feed_type")
                .select("feed_type_id", count="exact", head=True)
                .eq("farm_id", farm_id)
                .eq("species_id", species_id)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Feed-type count query failed")
            raise FeedTypeDataAccessError from exc
        if response.count is None:
            logger.error("Feed-type count query returned no total count")
            raise FeedTypeDataAccessError(
                "Feed-type count query returned no total count"
            )
        return [], response.count
