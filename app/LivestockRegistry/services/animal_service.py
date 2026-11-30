from uuid import UUID

from app.LivestockRegistry.dao.lifecycle_event_repository import (
    LifecycleEventDataAccessError,
    LifecycleEventRepository,
)
from app.LivestockRegistry.dao.animal_repository import (
    AnimalDataAccessError,
    AnimalRepository,
)
from app.LivestockRegistry.dto.animal_create import AnimalCreate
from app.LivestockRegistry.dto.animal_response import (
    AnimalDetails,
    AnimalDetailsResponse,
    AnimalLifecycleHistoryItem,
    AnimalResponse,
)
from app.LivestockRegistry.dto.animal_update import AnimalUpdate


class AnimalUnavailableError(Exception):
    pass


class AnimalNotFoundError(Exception):
    pass


class FarmAccessDeniedError(Exception):
    pass


class InvalidAnimalUpdateError(Exception):
    pass


class AnimalService:
    def __init__(
        self,
        repository: AnimalRepository,
        lifecycle_event_repository: LifecycleEventRepository,
    ) -> None:
        self._repository = repository
        self._lifecycle_event_repository = lifecycle_event_repository

    def list_animals(
        self,
        farm_id: UUID,
        farm_ids: list[str],
    ) -> list[AnimalResponse]:
        if str(farm_id) not in farm_ids:
            raise FarmAccessDeniedError
        try:
            rows = self._repository.list_by_farms([str(farm_id)])
            return [AnimalResponse.model_validate(row) for row in rows]
        except AnimalDataAccessError as exc:
            raise AnimalUnavailableError from exc

    def create_animal(
        self,
        animal: AnimalCreate,
        farm_ids: list[str],
    ) -> AnimalResponse:
        if str(animal.farm_id) not in farm_ids:
            raise FarmAccessDeniedError
        try:
            row = self._repository.create(animal.model_dump(mode="json"))
            return AnimalResponse.model_validate(row)
        except AnimalDataAccessError as exc:
            raise AnimalUnavailableError from exc

    def get_animal(
        self,
        animal_id: UUID,
        farm_ids: list[str],
    ) -> AnimalDetailsResponse:
        row = self._get_details_row(animal_id, farm_ids)
        try:
            event_rows = self._lifecycle_event_repository.list_by_animal(
                str(animal_id)
            )
        except LifecycleEventDataAccessError as exc:
            raise AnimalUnavailableError from exc

        history = [
            AnimalLifecycleHistoryItem.model_validate(
                {
                    **event_row,
                    "animal_identifier": row.get("identifier_number"),
                    "animal_name": row.get("name"),
                }
            )
            for event_row in event_rows
        ]
        return AnimalDetailsResponse(
            farm_name=self._related_name(row, "farm", "farm_name"),
            data=AnimalDetails(
                animal_id=row["animal_id"],
                farm_id=row["farm_id"],
                species_name=self._related_name(row, "species", "species_name"),
                breed_name=self._related_name(row, "breed", "breed_name"),
                animal_group_name=self._related_name(
                    row,
                    "animal_group",
                    "group_name",
                ),
                identifier_number=row.get("identifier_number"),
                name=row.get("name"),
                sex=row["sex"],
                birth_date=row.get("birth_date"),
                current_status=row["current_status"],
                remarks=row.get("remarks"),
            ),
            history=history,
        )

    def update_animal(
        self,
        animal_id: UUID,
        animal: AnimalUpdate,
        farm_ids: list[str],
    ) -> AnimalResponse:
        self._get_row(animal_id, farm_ids)
        update_data = animal.model_dump(mode="json", exclude_unset=True)
        if not update_data:
            raise InvalidAnimalUpdateError("Provide at least one field to update")

        target_farm_id = update_data.get("farm_id")
        if target_farm_id is not None and str(target_farm_id) not in farm_ids:
            raise FarmAccessDeniedError

        try:
            row = self._repository.update(str(animal_id), farm_ids, update_data)
        except AnimalDataAccessError as exc:
            raise AnimalUnavailableError from exc
        if row is None:
            raise AnimalNotFoundError
        return AnimalResponse.model_validate(row)

    def delete_animal(self, animal_id: UUID, farm_ids: list[str]) -> None:
        self._get_row(animal_id, farm_ids)
        try:
            deleted = self._repository.delete(str(animal_id), farm_ids)
        except AnimalDataAccessError as exc:
            raise AnimalUnavailableError from exc
        if not deleted:
            raise AnimalNotFoundError

    def _get_row(
        self,
        animal_id: UUID,
        farm_ids: list[str],
    ) -> dict[str, object]:
        if not farm_ids:
            raise AnimalNotFoundError
        try:
            row = self._repository.get_by_id(str(animal_id), farm_ids)
        except AnimalDataAccessError as exc:
            raise AnimalUnavailableError from exc
        if row is None:
            raise AnimalNotFoundError
        return row

    def _get_details_row(
        self,
        animal_id: UUID,
        farm_ids: list[str],
    ) -> dict[str, object]:
        if not farm_ids:
            raise AnimalNotFoundError
        try:
            row = self._repository.get_details_by_id(str(animal_id), farm_ids)
        except AnimalDataAccessError as exc:
            raise AnimalUnavailableError from exc
        if row is None:
            raise AnimalNotFoundError
        return row

    @staticmethod
    def _related_name(
        row: dict[str, object],
        relation: str,
        name_field: str,
    ) -> str | None:
        related_row = row.get(relation)
        if not isinstance(related_row, dict):
            return None
        name = related_row.get(name_field)
        return name if isinstance(name, str) else None
