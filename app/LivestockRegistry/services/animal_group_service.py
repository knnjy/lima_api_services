from uuid import UUID

from app.LivestockRegistry.dao.lifecycle_event_repository import (
    LifecycleEventDataAccessError,
    LifecycleEventRepository,
)
from app.LivestockRegistry.dao.animal_group_repository import (
    AnimalGroupDataAccessError,
    AnimalGroupRepository,
)
from app.LivestockRegistry.dto.animal_group_detail_response import (
    AnimalGroupDetail,
    EventType,
    LifecycleHistoryItem,
)
from app.LivestockRegistry.dto.animal_group_schema import (
    AnimalListResponse,
    AnimalGroupCreate,
    AnimalGroupResponse,
    AnimalGroupUpdate,
)
from app.LivestockRegistry.services.species_service import (
    SpeciesNotFoundError,
    SpeciesService,
    SpeciesUnavailableError,
)
from app.common.dto.page_meta_dto import PageMeta


class AnimalGroupUnavailableError(Exception):
    pass


class AnimalGroupNotFoundError(Exception):
    pass


class AnimalGroupFarmAccessDeniedError(Exception):
    pass


class AnimalGroupSpeciesNotFoundError(Exception):
    pass


class InvalidAnimalGroupUpdateError(Exception):
    pass


_EVENT_TYPE_DIRECTIONS: dict[EventType, int] = {
    "initial": 1,
    "born": 1,
    "purchased": 1,
    "sold": -1,
    "died": -1,
    "harvested": -1,
    "culled": -1,
    "lost": -1,
    "correction_increase": 1,
    "correction_decrease": -1,
}


class AnimalGroupService:
    def __init__(
        self,
        repository: AnimalGroupRepository,
        species_service: SpeciesService,
        lifecycle_event_repository: LifecycleEventRepository,
    ) -> None:
        self._repository = repository
        self._species_service = species_service
        self._lifecycle_event_repository = lifecycle_event_repository

    def list_animal_groups(
        self,
        farm_id: UUID,
        farm_ids: list[str],
        page: int,
        page_size: int,
    ) -> AnimalListResponse:
        if str(farm_id) not in farm_ids:
            raise AnimalGroupFarmAccessDeniedError
        try:
            rows, total = self._repository.list_by_farms(
                [str(farm_id)],
                page,
                page_size,
            )
            data = [self._to_animal_group_response(row) for row in rows]
        except AnimalGroupDataAccessError as exc:
            raise AnimalGroupUnavailableError from exc
        total_pages = (total + page_size - 1) // page_size
        return AnimalListResponse(
            data=data,
            meta=PageMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages,
            ),
        )

    def create_animal_group(
        self,
        animal_group: AnimalGroupCreate,
        farm_ids: list[str],
    ) -> AnimalGroupResponse:
        if str(animal_group.farm_id) not in farm_ids:
            raise AnimalGroupFarmAccessDeniedError
        try:
            self._species_service.get_species(animal_group.species_id)
        except SpeciesNotFoundError as exc:
            raise AnimalGroupSpeciesNotFoundError from exc
        except SpeciesUnavailableError as exc:
            raise AnimalGroupUnavailableError from exc

        try:
            row = self._repository.create(animal_group.model_dump(mode="json"))
            return self._to_animal_group_response(row)
        except AnimalGroupDataAccessError as exc:
            raise AnimalGroupUnavailableError from exc

    def get_animal_group(
        self,
        animal_group_id: UUID,
        farm_ids: list[str],
    ) -> AnimalGroupDetail:
        row = self._get_row(animal_group_id, farm_ids)
        try:
            event_rows = self._lifecycle_event_repository.list_by_animal_group(
                str(animal_group_id)
            )
        except LifecycleEventDataAccessError as exc:
            raise AnimalGroupUnavailableError from exc

        has_initial_event = any(
            event_row.get("event_type") == "initial" for event_row in event_rows
        )
        head_count_after = 0 if has_initial_event else int(row["initial_head_count"])
        history: list[LifecycleHistoryItem] = []
        for event_row in event_rows:
            event_type = event_row.get("event_type")
            if (
                not isinstance(event_type, str)
                or event_type not in _EVENT_TYPE_DIRECTIONS
            ):
                raise ValueError(f"Unsupported lifecycle event type: {event_type}")

            head_count_affected = event_row.get("head_count_affected")
            if head_count_affected is not None and not isinstance(
                head_count_affected, int
            ):
                raise ValueError(
                    "Lifecycle event head_count_affected must be an integer"
                )

            signed_change = (
                head_count_affected * _EVENT_TYPE_DIRECTIONS[event_type]
                if head_count_affected is not None
                else None
            )
            if signed_change is not None:
                head_count_after += signed_change

            history.append(
                LifecycleHistoryItem.model_validate(
                    {
                        **event_row,
                        "signed_change": signed_change,
                        "head_count_after": head_count_after,
                    }
                )
            )

        return AnimalGroupDetail(
            data=self._to_animal_group_response(row),
            history=history,
            history_total=len(history),
        )

    def update_animal_group(
        self,
        animal_group_id: UUID,
        animal_group: AnimalGroupUpdate,
        farm_ids: list[str],
    ) -> AnimalGroupResponse:
        self._get_row(animal_group_id, farm_ids)
        update_data = animal_group.model_dump(mode="json", exclude_unset=True)
        if not update_data:
            raise InvalidAnimalGroupUpdateError("Provide at least one field to update")

        try:
            row = self._repository.update(
                str(animal_group_id),
                farm_ids,
                update_data,
            )
        except AnimalGroupDataAccessError as exc:
            raise AnimalGroupUnavailableError from exc
        if row is None:
            raise AnimalGroupNotFoundError
        return self._to_animal_group_response(row)

    def delete_animal_group(
        self,
        animal_group_id: UUID,
        farm_ids: list[str],
    ) -> None:
        self._get_row(animal_group_id, farm_ids)
        try:
            deleted = self._repository.delete(str(animal_group_id), farm_ids)
        except AnimalGroupDataAccessError as exc:
            raise AnimalGroupUnavailableError from exc
        if not deleted:
            raise AnimalGroupNotFoundError

    def _get_row(
        self,
        animal_group_id: UUID,
        farm_ids: list[str],
    ) -> dict[str, object]:
        if not farm_ids:
            raise AnimalGroupNotFoundError
        try:
            row = self._repository.get_by_id(str(animal_group_id), farm_ids)
        except AnimalGroupDataAccessError as exc:
            raise AnimalGroupUnavailableError from exc
        if row is None:
            raise AnimalGroupNotFoundError
        return row

    @staticmethod
    def _to_animal_group_response(row: dict[str, object]) -> AnimalGroupResponse:
        species = row.get("species")
        if not isinstance(species, dict) or not isinstance(
            species.get("species_name"), str
        ):
            raise AnimalGroupUnavailableError(
                "Animal-group query did not return its species name"
            )
        return AnimalGroupResponse.model_validate(
            {**row, "species_name": species["species_name"]}
        )
