from fastapi import APIRouter, status

from app.Farm.FarmMemberships.controllers.farm_membership_controllers import (
    FarmMembershipController,
)
from app.Farm.FarmMemberships.dto.farm_membership_schema import (
    MembershipListResponse,
)

router = APIRouter(prefix="/me", tags=["me"])
farm_memberships_router = APIRouter(
    prefix="/me/farms/{farm_id}/memberships",
    tags=["farm-memberships"],
)

controller = FarmMembershipController()

router.add_api_route(
    "/farms",
    controller.get_my_farm_memberships,
    methods=["GET"],
    response_model=list[dict],
)

farm_memberships_router.add_api_route(
    "",
    controller.list_farm_memberships,
    methods=["GET"],
    response_model=MembershipListResponse,
)

farm_memberships_router.add_api_route(
    "/{membership_id}",
    controller.remove_farm_membership,
    methods=["DELETE"],
    status_code=status.HTTP_204_NO_CONTENT,
)
