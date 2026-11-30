from uuid import UUID

from fastapi import Depends, HTTPException, Query, status

from app.FeedAndInventory.FeedType.dto.feed_type_response_schema import (
    FeedTypeListResponse,
)
from app.FeedAndInventory.FeedType.services.feed_type_service import (
    FeedTypeFarmAccessDeniedError,
    FeedTypeService,
    FeedTypeSpeciesNotFoundError,
    FeedTypeUnavailableError,
)
from app.FeedAndInventory.FeedType.utils.feed_type_dependencies import (
    get_feed_type_service,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    get_authenticated_farm_user,
)


class FeedTypeController:
    def list_by_species(
        self,
        farm_id: UUID,
        species_id: int,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=10, ge=1, le=50),
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        feed_type_service: FeedTypeService = Depends(get_feed_type_service),
    ) -> FeedTypeListResponse:
        try:
            return feed_type_service.list_by_species(
                farm_id,
                species_id,
                [membership.farm_id for membership in context.memberships],
                page,
                page_size,
            )
        except FeedTypeFarmAccessDeniedError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this farm",
            ) from exc
        except FeedTypeSpeciesNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Species not found",
            ) from exc
        except FeedTypeUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Feed-type service is unavailable",
            ) from exc
