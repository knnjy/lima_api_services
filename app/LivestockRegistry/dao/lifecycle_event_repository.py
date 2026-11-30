import httpx
from postgrest.exceptions import APIError
from supabase import Client


class LifecycleEventDataAccessError(Exception):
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
