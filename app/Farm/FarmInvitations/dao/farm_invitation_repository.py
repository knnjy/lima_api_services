import logging

import httpx
from postgrest.exceptions import APIError
from supabase import Client


logger = logging.getLogger(__name__)


class FarmInvitationDataAccessError(Exception):
    pass


class PendingFarmInvitationExistsError(Exception):
    pass


class FarmInvitationRepository:
    def __init__(self, client: Client) -> None:
        self._client = client

    def list_by_farm(self, farm_id: str) -> list[dict[str, object]]:
        try:
            response = (
                self._client.table("farm_invitation")
                .select("*")
                .eq("farm_id", farm_id)
                .order("created_at", desc=True)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Farm invitation list failed")
            raise FarmInvitationDataAccessError from exc
        return response.data

    def list_by_email(self, email: str) -> list[dict[str, object]]:
        try:
            response = (
                self._client.table("farm_invitation")
                .select("*")
                .eq("email", email)
                .order("created_at", desc=True)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Farm invitation recipient list failed")
            raise FarmInvitationDataAccessError from exc
        return response.data

    def get_farm_name(self, farm_id: str) -> str | None:
        try:
            response = self._client.rpc(
                "get_invited_farm_name",
                {"p_farm_id": farm_id},
            ).execute()
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Farm name lookup failed")
            raise FarmInvitationDataAccessError from exc
        return response.data[0]["farm_name"] if response.data else None

    def get_by_id(
        self,
        farm_id: str,
        invitation_id: str,
    ) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("farm_invitation")
                .select("*")
                .eq("farm_id", farm_id)
                .eq("invitation_id", invitation_id)
                .limit(1)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Farm invitation lookup failed")
            raise FarmInvitationDataAccessError from exc
        return response.data[0] if response.data else None

    def get_token_by_id(
        self,
        invitation_id: str,
    ) -> dict[str, object] | None:
        try:
            response = (
                self._client.table("farm_invitation")
                .select(
                    "invitation_id,email,phone,status,expires_at,token_ciphertext"
                )
                .eq("invitation_id", invitation_id)
                .limit(1)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Farm invitation token lookup failed")
            raise FarmInvitationDataAccessError from exc
        return response.data[0] if response.data else None

    def accept_by_token_hash(self, token_hash: str) -> dict[str, object]:
        try:
            response = self._client.rpc(
                "accept_farm_invitation",
                {"p_token_hash": token_hash},
            ).execute()
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Farm invitation acceptance failed")
            raise FarmInvitationDataAccessError from exc
        if not isinstance(response.data, dict):
            raise FarmInvitationDataAccessError(
                "Farm invitation acceptance returned an invalid response"
            )
        return response.data

    def decline_by_token_hash(self, token_hash: str) -> dict[str, object]:
        try:
            response = self._client.rpc(
                "decline_farm_invitation",
                {"p_token_hash": token_hash},
            ).execute()
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Farm invitation decline failed")
            raise FarmInvitationDataAccessError from exc
        if not isinstance(response.data, dict):
            raise FarmInvitationDataAccessError(
                "Farm invitation decline returned an invalid response"
            )
        return response.data

    def create(self, invitation_data: dict[str, object]) -> dict[str, object]:
        try:
            response = (
                self._client.table("farm_invitation")
                .insert(invitation_data)
                .select("*")
                .execute()
            )
        except APIError as exc:
            if (
                exc.code == "23505"
                and any(
                    constraint in exc.message
                    for constraint in (
                        "uq_invitation_pending_phone",
                        "uq_invitation_pending_email",
                    )
                )
            ):
                raise PendingFarmInvitationExistsError from exc
            logger.exception("Farm invitation insert failed")
            raise FarmInvitationDataAccessError from exc
        except httpx.HTTPError as exc:
            logger.exception("Farm invitation insert failed")
            raise FarmInvitationDataAccessError from exc
        if not response.data:
            raise FarmInvitationDataAccessError(
                "Farm invitation insert returned no row"
            )
        return response.data[0]

    def cancel(self, farm_id: str, invitation_id: str) -> bool:
        try:
            response = (
                self._client.table("farm_invitation")
                .update({"status": "cancelled"})
                .eq("farm_id", farm_id)
                .eq("invitation_id", invitation_id)
                .eq("status", "pending")
                .select("invitation_id")
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            logger.exception("Farm invitation cancellation failed")
            raise FarmInvitationDataAccessError from exc
        return bool(response.data)


