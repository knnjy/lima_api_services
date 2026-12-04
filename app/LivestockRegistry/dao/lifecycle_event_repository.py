import logging

import httpx
from postgrest.exceptions import APIError
from supabase import Client

logger = logging.getLogger(__name__)


class LifecycleEventDataAccessError(Exception):
    pass


class LifecycleEventConflictError(Exception):
    pass


class LifecycleEventRepository:
    def __init__(self, client: Client) -> None:
        self._client = client

    def list_by_animal_group(
        self,
        animal_group_id: str,
    ) -> list[dict[str, object]]:
        try:
            response = (
                self._client.table("lifecycle_event")
                .select("*")
                .eq("animal_group_id", animal_group_id)
                .order("event_date")
                .order("created_at")
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            raise LifecycleEventDataAccessError from exc
        return response.data

    def list_by_animal(self, animal_id: str) -> list[dict[str, object]]:
        try:
            response = (
                self._client.table("lifecycle_event")
                .select("*")
                .eq("animal_id", animal_id)
                .order("event_date")
                .order("created_at")
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            raise LifecycleEventDataAccessError from exc
        return response.data

    def create_for_animal(
        self,
        event_data: dict[str, object],
    ) -> dict[str, object]:
        try:
            response = (
                self._client.table("lifecycle_event")
                .insert(event_data)
                .select("*")
                .execute()
            )
        except APIError as exc:
            if exc.code == "P0001":
                raise LifecycleEventConflictError from exc
            logger.exception("Animal lifecycle event insert failed")
            raise LifecycleEventDataAccessError from exc
        except httpx.HTTPError as exc:
            logger.exception("Animal lifecycle event insert failed")
            raise LifecycleEventDataAccessError from exc
        if not response.data:
            raise LifecycleEventDataAccessError(
                "Animal lifecycle event insert returned no row"
            )
        return response.data[0]
