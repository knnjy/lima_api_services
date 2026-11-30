from uuid import UUID

from app.FeedAndInventory.FeedType.dao.feed_type_repository import (
    FeedTypeDataAccessError,
    FeedTypeRepository,
)
from app.FeedAndInventory.FeedType.dto.feed_type_response_schema import (
    FeedTypeListResponse,
    FeedTypeResponse,
)
from app.common.dao.species_name_repository import (
    SpeciesNameDataAccessError,
    SpeciesNameRepository,
)
from app.common.dto.page_meta_dto import PageMeta


class FeedTypeUnavailableError(Exception):
    pass


class FeedTypeFarmAccessDeniedError(Exception):
    pass


class FeedTypeSpeciesNotFoundError(Exception):
    pass


class FeedTypeService:
    def __init__(
        self,
        repository: FeedTypeRepository,
        species_name_repository: SpeciesNameRepository,
    ) -> None:
        self._repository = repository
        self._species_name_repository = species_name_repository

    def list_by_species(
        self,
        farm_id: UUID,
        species_id: int,
        farm_ids: list[str],
        page: int,
        page_size: int,
    ) -> FeedTypeListResponse:
        if str(farm_id) not in farm_ids:
            raise FeedTypeFarmAccessDeniedError

        try:
            species_name = self._species_name_repository.get_species_name(species_id)
            if species_name is None:
                raise FeedTypeSpeciesNotFoundError
            rows, total = self._repository.list_by_farm_and_species(
                str(farm_id),
                species_id,
                page,
                page_size,
            )
        except (FeedTypeDataAccessError, SpeciesNameDataAccessError) as exc:
            raise FeedTypeUnavailableError from exc

        total_pages = (total + page_size - 1) // page_size
        return FeedTypeListResponse(
            feed_for=species_name,
            data=[FeedTypeResponse.model_validate(row) for row in rows],
            meta=PageMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages,
            ),
        )
