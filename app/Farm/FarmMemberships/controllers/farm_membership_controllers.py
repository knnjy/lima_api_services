from typing import Any
from uuid import UUID

from fastapi import Depends, HTTPException, Response, status

from app.Authentication.dependencies import (
    AuthenticatedUser,
    get_authenticated_user,
)
from app.Farm.FarmInvitations.services.farm_invitation_service import (
    FarmInvitationService,
    FarmInvitationUnavailableError,
)
from app.Farm.FarmInvitations.utils.farm_invitation_dependencies import (
    get_farm_invitation_service,
)
from app.Farm.FarmManagement.constants import FARM_ROLE_NAMES
from app.Farm.FarmMemberships.dto.farm_membership_schema import (
    MembershipListResponse,
    MembershipResponse,
    PendingInvitationResponse,
)
from app.Farm.FarmMemberships.utils.membership_dependencies import (
    get_farm_membership_service,
)
from app.Farm.FarmMemberships.services.farm_membership_service import (
    FarmMembershipNotFoundError,
    FarmMembershipRemovalNotAllowedError,
    FarmMembershipService,
    FarmMembershipUnavailableError,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    get_authenticated_farm_user,
)


class FarmMembershipController:
    def get_my_farm_memberships(
        self,
        authenticated_user: AuthenticatedUser = Depends(get_authenticated_user),
        membership_service: FarmMembershipService = Depends(
            get_farm_membership_service
        ),
    ) -> list[dict[str, Any]]:
        try:
            return membership_service.get_active_memberships(
                str(authenticated_user.user.id)
            )
        except FarmMembershipUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Farm membership service is unavailable",
            ) from exc

    def list_farm_memberships(
        self,
        farm_id: UUID,
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        membership_service: FarmMembershipService = Depends(
            get_farm_membership_service
        ),
        invitation_service: FarmInvitationService = Depends(
            get_farm_invitation_service
        ),
    ) -> MembershipListResponse:
        self._require_owner(context, farm_id)
        try:
            memberships = membership_service.list_current_members_by_farm(
                str(farm_id)
            )
            invitations = invitation_service.list_invitations(farm_id)
        except (
            FarmMembershipUnavailableError,
            FarmInvitationUnavailableError,
        ) as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Farm membership service is unavailable",
            ) from exc

        pending_invitations = []
        for invitation in invitations:
            if invitation.status != "pending":
                continue
            try:
                role_name = FARM_ROLE_NAMES[invitation.role_id]
            except KeyError as exc:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Farm membership service is unavailable",
                ) from exc
            pending_invitations.append(
                PendingInvitationResponse(
                    invitation_id=invitation.invitation_id,
                    email=invitation.email,
                    phone=invitation.phone,
                    member_name=None,
                    role_id=invitation.role_id,
                    role_name=role_name,
                )
            )

        return MembershipListResponse(
            memberships=memberships,
            total_count=len(memberships),
            pending_invitations=pending_invitations,
        )

    def remove_farm_membership(
        self,
        farm_id: UUID,
        membership_id: UUID,
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        membership_service: FarmMembershipService = Depends(
            get_farm_membership_service
        ),
    ) -> Response:
        self._require_owner(context, farm_id)
        try:
            membership_service.remove_membership(
                str(farm_id),
                str(membership_id),
                str(context.authenticated_user.user.id),
            )
        except FarmMembershipNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Farm membership not found",
            ) from exc
        except FarmMembershipRemovalNotAllowedError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Farm owners and your own membership cannot be removed",
            ) from exc
        except FarmMembershipUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Farm membership service is unavailable",
            ) from exc

        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @staticmethod
    def _require_owner(
        context: AuthenticatedFarmUser,
        farm_id: UUID,
    ) -> None:
        farm_id_str = str(farm_id)
        if not any(
            membership.farm_id == farm_id_str and membership.role_id == "1"
            for membership in context.memberships
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only farm owners can list farm memberships",
            )
