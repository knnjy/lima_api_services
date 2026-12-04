from uuid import UUID

from app.Farm.FarmMemberships.dao.farm_membership_repository import (
    FarmMembershipDataAccessError,
    FarmMembershipRepository,
)
from app.Farm.FarmMemberships.dto.farm_membership_schema import (
    FarmMembershipCreate,
    MembershipResponse,
)
from app.Farm.FarmManagement.constants import FARM_ROLE_NAMES


class FarmMembershipUnavailableError(Exception):
    pass


class FarmNotFoundError(Exception):
    pass


class FarmMembershipNotFoundError(Exception):
    pass


class FarmMembershipRemovalNotAllowedError(Exception):
    pass


class FarmMembershipService:
    def __init__(self, repository: FarmMembershipRepository) -> None:
        self._repository = repository

    def get_active_memberships(self, user_id: str) -> list[dict[str, object]]:
        try:
            return self._repository.get_active_memberships(user_id)
        except FarmMembershipDataAccessError as exc:
            raise FarmMembershipUnavailableError from exc

    def list_by_farm(self, farm_id: str) -> list[dict[str, object]]:
        try:
            return self._repository.list_by_farm(farm_id)
        except FarmMembershipDataAccessError as exc:
            raise FarmMembershipUnavailableError from exc

    def remove_membership(
        self,
        farm_id: str,
        membership_id: str,
        requesting_user_id: str,
    ) -> dict[str, object]:
        try:
            membership = self._repository.get_membership_by_id(
                farm_id,
                membership_id,
            )
        except FarmMembershipDataAccessError as exc:
            raise FarmMembershipUnavailableError from exc

        if membership is None or membership.get("status") != "active":
            raise FarmMembershipNotFoundError

        try:
            role_id = int(membership["role_id"])
            member_user_id = str(membership["user_id"])
        except (KeyError, TypeError, ValueError) as exc:
            raise FarmMembershipUnavailableError(
                "Farm membership returned invalid data"
            ) from exc

        if role_id == 1 or member_user_id == requesting_user_id:
            raise FarmMembershipRemovalNotAllowedError

        try:
            removed_membership = self._repository.remove_membership(
                farm_id,
                membership_id,
            )
        except FarmMembershipDataAccessError as exc:
            raise FarmMembershipUnavailableError from exc

        if removed_membership is None:
            raise FarmMembershipNotFoundError

        return removed_membership

    def list_current_members_by_farm(
        self,
        farm_id: str,
    ) -> list[MembershipResponse]:
        try:
            rows = self._repository.list_by_farm(farm_id)
            active_rows = [
                row for row in rows if row.get("status") == "active"
            ]
            user_ids = sorted(
                {
                    str(row["user_id"])
                    for row in active_rows
                    if row.get("user_id") is not None
                }
            )
            profiles = self._repository.get_profiles_by_user_ids(user_ids)
        except FarmMembershipDataAccessError as exc:
            raise FarmMembershipUnavailableError from exc

        profiles_by_user_id = {
            str(profile["user_id"]): profile
            for profile in profiles
            if profile.get("user_id") is not None
        }
        try:
            return [
                self._membership_response(row, profiles_by_user_id)
                for row in active_rows
            ]
        except (KeyError, TypeError, ValueError) as exc:
            raise FarmMembershipUnavailableError(
                "Farm membership returned invalid data"
            ) from exc

    def create_membership(
        self, member_data: FarmMembershipCreate
    ) -> dict[str, object]:
        try:
            if not self._repository.farm_exists(str(member_data.farm_id)):
                raise FarmNotFoundError

            return self._repository.create_membership(member_data)
        except FarmMembershipDataAccessError as exc:
            raise FarmMembershipUnavailableError from exc

    @staticmethod
    def _membership_response(
        row: dict[str, object],
        profiles_by_user_id: dict[str, dict[str, object]],
    ) -> MembershipResponse:
        user_id = str(row["user_id"])
        role_id = int(row["role_id"])
        role_name = FARM_ROLE_NAMES[role_id]
        profile = profiles_by_user_id.get(user_id, {})
        name_parts = [
            profile.get(field_name)
            for field_name in (
                "first_name",
                "middle_name",
                "last_name",
                "suffix",
            )
        ]
        member_name = " ".join(
            part.strip()
            for part in name_parts
            if isinstance(part, str) and part.strip()
        ) or None

        return MembershipResponse(
            membership_id=UUID(str(row["id"])),
            email=profile.get("email"),
            member_name=member_name,
            role_id=role_id,
            role_name=role_name,
        )
