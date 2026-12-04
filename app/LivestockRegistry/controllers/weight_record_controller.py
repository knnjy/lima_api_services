from fastapi import Depends, HTTPException, Query, status

from app.LivestockRegistry.dto.weight_record_schema import (
    WeightRecordCreate,
    WeightRecordListResponse,
    WeightRecordQuery,
    WeightRecordResponse,
)
from app.LivestockRegistry.services.weight_record_service import (
    WeightRecordService,
    WeightRecordTargetNotFoundError,
    WeightRecordUnavailableError,
)
from app.LivestockRegistry.utils.weight_record_dependencies import (
    get_weight_record_service,
)
from app.common.dependencies.farm_access import (
    AuthenticatedFarmUser,
    get_authenticated_farm_user,
)


class WeightRecordController:
    def create_record(
        self,
        record: WeightRecordCreate,
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        service: WeightRecordService = Depends(get_weight_record_service),
    ) -> WeightRecordResponse:
        farm_ids = [membership.farm_id for membership in context.memberships]
        membership_ids_by_farm = {
            membership.farm_id: membership.membership_id
            for membership in context.memberships
            if membership.membership_id is not None
        }
        try:
            return service.create_record(
                record,
                farm_ids,
                membership_ids_by_farm,
            )
        except WeightRecordTargetNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Animal or animal group not found",
            ) from exc
        except WeightRecordUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Weight-record service is unavailable",
            ) from exc

    def list_records(
        self,
        query: WeightRecordQuery,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=10, ge=1, le=50),
        context: AuthenticatedFarmUser = Depends(get_authenticated_farm_user),
        service: WeightRecordService = Depends(get_weight_record_service),
    ) -> WeightRecordListResponse:
        farm_ids = [membership.farm_id for membership in context.memberships]
        try:
            return service.list_records(query, farm_ids, page, page_size)
        except WeightRecordTargetNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Animal or animal group not found",
            ) from exc
        except WeightRecordUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Weight-record service is unavailable",
            ) from exc
