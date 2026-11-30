from uuid import UUID

from app.Health.HealthReport.dao.health_observation_repository import (
    HealthObservationDataAccessError,
    HealthObservationRepository,
)
from app.Health.HealthReport.dto.health_observation_schema import (
    HealthObservationListResponse,
    HealthObservationResponse,
)
from app.common.dto.page_meta_dto import PageMeta


class HealthObservationUnavailableError(Exception):
    pass


class HealthObservationFarmAccessDeniedError(Exception):
    pass


class HealthObservationService:
    def __init__(self, repository: HealthObservationRepository) -> None:
        self._repository = repository

    def list_by_farm_and_species(
        self,
        farm_id: UUID,
        species_id: int,
        farm_ids: list[str],
        page: int,
        page_size: int,
    ) -> HealthObservationListResponse:
        if str(farm_id) not in farm_ids:
            raise HealthObservationFarmAccessDeniedError

        try:
            rows, total = self._repository.list_by_farm_and_species(
                str(farm_id),
                species_id,
                page,
                page_size,
            )
        except HealthObservationDataAccessError as exc:
            raise HealthObservationUnavailableError from exc

        return HealthObservationListResponse(
            data=[HealthObservationResponse.model_validate(row) for row in rows],
            meta=PageMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=(total + page_size - 1) // page_size,
            ),
        )
