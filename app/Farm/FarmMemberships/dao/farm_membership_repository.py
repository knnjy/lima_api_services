import logging

import httpx
from postgrest.exceptions import APIError
from supabase import Client

from app.Farm.FarmMemberships.dto.farm_membership_schema import FarmMembershipCreate


logger = logging.getLogger(__name__)


class FarmMembershipDataAccessError(Exception):
    pass


class FarmMembershipRepository:
    def __init__(self, client: Client) -> None:
        self._client = client

    def get_active_memberships(self, user_id: str) -> list[dict[str, object]]:
        try:
            response = (
                self._client.table("farm_membership")
                .select("*")
                .eq("user_id", user_id)
                .eq("status", "active")
                .order("joined_at")
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Farm membership lookup failed")
            raise FarmMembershipDataAccessError from exc

        return response.data

    def list_by_farm(self, farm_id: str) -> list[dict[str, object]]:
        try:
            response = (
                self._client.table("farm_membership")
                .select("*")
                .eq("farm_id", farm_id)
                .order("joined_at")
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Farm member list query failed")
            raise FarmMembershipDataAccessError from exc

        return response.data

    def get_membership_by_id(
        self,
        farm_id: str,
        membership_id: str,
    ) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("farm_membership")
                .select("id,user_id,role_id,status")
                .eq("farm_id", farm_id)
                .eq("id", membership_id)
                .limit(1)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Farm membership lookup by ID failed")
            raise FarmMembershipDataAccessError from exc

        return response.data[0]

    def remove_membership(
        self,
        farm_id: str,
        membership_id: str,
    ) -> dict[str, object] | None:
        try:
            response = self._client.rpc(
                "remove_farm_membership",
                {
                    "p_farm_id": farm_id,
                    "p_membership_id": membership_id,
                },
            ).execute()
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Farm membership removal failed")
            raise FarmMembershipDataAccessError from exc

        if not response.data:
            return None
        if (
            not isinstance(response.data, list)
            or not isinstance(response.data[0], dict)
        ):
            raise FarmMembershipDataAccessError(
                "Farm membership removal returned an invalid response"
            )

        return response.data[0] if response.data else None

    def get_profiles_by_user_ids(
        self,
        user_ids: list[str],
    ) -> list[dict[str, object]]:
        if not user_ids:
            return []

        try:
            response = (
                self._client.table("profile")
                .select(
                    "user_id,first_name,middle_name,last_name,suffix"
                )
                .in_("user_id", user_ids)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Farm member profile lookup failed")
            raise FarmMembershipDataAccessError from exc

        return response.data

    def farm_exists(self, farm_id: str) -> bool:
        try:
            response = (
                self._client.table("farm")
                .select("farm_id")
                .eq("farm_id", farm_id)
                .limit(1)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Farm existence lookup failed")
            raise FarmMembershipDataAccessError from exc

        return bool(response.data)

    def create_membership(self, member_data: FarmMembershipCreate) -> dict[str, object]:
        try:
            response = (
                self._client.table("farm_membership")
                .insert(
                    {
                        "user_id": str(member_data.user_id),
                        "farm_id": str(member_data.farm_id),
                        "role_id": member_data.role_id,
                    }
                )
                .select("*")
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Farm membership insert failed")
            raise FarmMembershipDataAccessError from exc

        if not response.data:
            raise FarmMembershipDataAccessError(
                "Farm membership insert returned no row"
            )
        return response.data[0]
