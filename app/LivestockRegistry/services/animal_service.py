import logging
from uuid import UUID

from app.LivestockRegistry.dao.lifecycle_event_repository import (
    LifecycleEventConflictError,
    LifecycleEventDataAccessError,
    LifecycleEventRepository,
)
from app.LivestockRegistry.dao.animal_repository import (
    AnimalDataAccessError,
    AnimalRepository,
)
from app.LivestockRegistry.dto.animal_create import AnimalCreate
from app.LivestockRegistry.dto.animal_lifecycle_event_create import (
    AnimalLifecycleEventCreate,
)
from app.LivestockRegistry.dto.animal_response import (
    AnimalCatalogItem,
    AnimalCatalogResponse,
    AnimalDetails,
    AnimalDetailsResponse,
    AnimalLifecycleHistoryItem,
    AnimalListResponse,
    AnimalResponse,
    VaccinationRecord,
)
from app.LivestockRegistry.dto.species_animal_counts import (
    AnimalSpeciesCountResponse,
    SpeciesAnimalCount,
)
from app.LivestockRegistry.dto.animal_update import AnimalUpdate
from app.common.dto.page_meta_dto import PageMeta

logger = logging.getLogger(__name__)

TERMINAL_ANIMAL_EVENT_TYPES = frozenset(
    {"sold", "died", "harvested", "culled", "lost"}
)


class AnimalUnavailableError(Exception):
    pass


class AnimalNotFoundError(Exception):
    pass


class FarmAccessDeniedError(Exception):
    pass


class InvalidAnimalUpdateError(Exception):
    pass


class AnimalLifecycleEventConflictError(Exception):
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
        species_id: int,
        farm_ids: list[str],
        page: int,
        page_size: int,
    ) -> AnimalListResponse:
        if str(farm_id) not in farm_ids:
            raise FarmAccessDeniedError
        try:
            rows, total = self._repository.list_by_farms(
                [str(farm_id)],
                species_id,
                page,
                page_size,
            )
            data = [self._to_animal_response(row) for row in rows]
        except AnimalDataAccessError as exc:
            raise AnimalUnavailableError from exc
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

    def catalog_by_farm(
        self,
        farm_id: UUID,
        farm_ids: list[str],
    ) -> AnimalCatalogResponse:
        if str(farm_id) not in farm_ids:
            raise FarmAccessDeniedError
        try:
            rows = self._repository.catalog_by_farm(str(farm_id))
        except AnimalDataAccessError as exc:
            raise AnimalUnavailableError from exc
        return AnimalCatalogResponse(
            data=[AnimalCatalogItem.model_validate(row) for row in rows]
        )

    def get_species_counts(
        self,
        farm_id: UUID,
        farm_ids: list[str],
    ) -> AnimalSpeciesCountResponse:
        if str(farm_id) not in farm_ids:
            raise FarmAccessDeniedError
        try:
            rows = self._repository.species_counts_by_farm(str(farm_id))
        except AnimalDataAccessError as exc:
            raise AnimalUnavailableError from exc

        return AnimalSpeciesCountResponse(
            data=[
                SpeciesAnimalCount(
                    species_id=int(row["species_id"]),
                    animal_count=int(row["animal_count"]),
                )
                for row in rows
            ],
            total_animal_count=(
                int(rows[0]["total_animal_count"]) if rows else 0
            ),
        )

    def create_animal(
        self,
        animal: AnimalCreate,
        farm_ids: list[str],
    ) -> AnimalResponse:
        if str(animal.farm_id) not in farm_ids:
            raise FarmAccessDeniedError
        try:
            row = self._repository.create(animal.model_dump(mode="json"))
            return self._to_animal_response(row)
        except AnimalDataAccessError as exc:
            raise AnimalUnavailableError from exc

    def create_lifecycle_event(
        self,
        animal_id: UUID,
        event: AnimalLifecycleEventCreate,
        farm_ids: list[str],
        membership_ids_by_farm: dict[str, str],
    ) -> AnimalLifecycleHistoryItem:
        animal_row = self._get_row(animal_id, farm_ids)
        farm_id = str(animal_row["farm_id"])
        membership_id = membership_ids_by_farm.get(farm_id)
        if membership_id is None:
            raise AnimalUnavailableError(
                "The active farm membership ID is unavailable"
            )

        try:
            event_rows = self._lifecycle_event_repository.list_by_animal(
                str(animal_id)
            )
        except LifecycleEventDataAccessError as exc:
            raise AnimalUnavailableError from exc

        if any(
            row.get("event_type") in TERMINAL_ANIMAL_EVENT_TYPES
            for row in event_rows
        ):
            raise AnimalLifecycleEventConflictError(
                "Cannot add lifecycle events after a terminal event"
            )
        if event.event_type == "initial" and any(
            row.get("event_type") == "initial" for row in event_rows
        ):
            raise AnimalLifecycleEventConflictError(
                "An initial lifecycle event already exists"
            )

        event_data: dict[str, object] = {
            "farm_id": farm_id,
            "animal_id": str(animal_id),
            "recorded_by_membership_id": membership_id,
            **event.model_dump(mode="json", exclude_none=True),
        }
        try:
            created_row = self._lifecycle_event_repository.create_for_animal(
                event_data
            )
        except LifecycleEventConflictError as exc:
            raise AnimalLifecycleEventConflictError(
                "Cannot add lifecycle events after a terminal event"
            ) from exc
        except LifecycleEventDataAccessError as exc:
            raise AnimalUnavailableError from exc

        return AnimalLifecycleHistoryItem.model_validate(
            {
                **created_row,
                "animal_identifier": animal_row.get("identifier_number"),
                "animal_name": animal_row.get("name"),
            }
        )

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
        vaccination_rows = row.get("vaccinations")
        if not isinstance(vaccination_rows, list):
            raise AnimalUnavailableError(
                "Animal details returned invalid vaccination data"
            )
        vaccinations = [
            VaccinationRecord.model_validate(record)
            for record in vaccination_rows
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
            vaccinations=vaccinations,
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
        return self._to_animal_response(row)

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
    def _to_animal_response(row: dict[str, object]) -> AnimalResponse:
        species = row.get("species")
        if not isinstance(species, dict) or not isinstance(
            species.get("species_name"), str
        ):
            logger.error(
                "Animal list row is missing its embedded species name "
                "(animal_id=%s)",
                row.get("animal_id"),
            )
            raise AnimalUnavailableError(
                "Animal query did not return its species name"
            )
        return AnimalResponse.model_validate(
            {**row, "species_name": species["species_name"]}
        )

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
