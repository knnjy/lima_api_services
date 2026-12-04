from uuid import UUID

from app.LivestockRegistry.dao.animal_group_repository import (
    AnimalGroupDataAccessError,
    AnimalGroupRepository,
)
from app.LivestockRegistry.dao.animal_repository import (
    AnimalDataAccessError,
    AnimalRepository,
)
from app.LivestockRegistry.dao.weight_record_repository import (
    WeightRecordDataAccessError,
    WeightRecordRepository,
)
from app.LivestockRegistry.dto.weight_record_schema import (
    WeightRecordCreate,
    WeightRecordListResponse,
    WeightRecordQuery,
    WeightRecordResponse,
    WeightRecordTarget,
)
from app.common.dto.page_meta_dto import PageMeta


class WeightRecordUnavailableError(Exception):
    pass


class WeightRecordTargetNotFoundError(Exception):
    pass


class WeightRecordService:
    def __init__(
        self,
        repository: WeightRecordRepository,
        animal_repository: AnimalRepository,
        animal_group_repository: AnimalGroupRepository,
    ) -> None:
        self._repository = repository
        self._animal_repository = animal_repository
        self._animal_group_repository = animal_group_repository

    def list_records(
        self,
        query: WeightRecordQuery,
        farm_ids: list[str],
        page: int,
        page_size: int,
    ) -> WeightRecordListResponse:
        self._get_target_farm_id(query, farm_ids)
        if query.animal_id is not None:
            try:
                rows, total_count = self._repository.list_by_animal(
                    str(query.animal_id),
                    page,
                    page_size,
                )
            except WeightRecordDataAccessError as exc:
                raise WeightRecordUnavailableError from exc
        else:
            animal_group_id = query.animal_group_id
            if animal_group_id is None:
                raise WeightRecordTargetNotFoundError
            try:
                rows, total_count = self._repository.list_by_animal_group(
                    str(animal_group_id),
                    page,
                    page_size,
                )
            except WeightRecordDataAccessError as exc:
                raise WeightRecordUnavailableError from exc

        return WeightRecordListResponse(
            data=[WeightRecordResponse.model_validate(row) for row in rows],
            meta=PageMeta(
                page=page,
                page_size=page_size,
                total=total_count,
                total_pages=(total_count + page_size - 1) // page_size,
            ),
        )

    def create_record(
        self,
        record: WeightRecordCreate,
        farm_ids: list[str],
        membership_ids_by_farm: dict[str, str],
    ) -> WeightRecordResponse:
        farm_id = self._get_target_farm_id(record, farm_ids)
        membership_id = membership_ids_by_farm.get(farm_id)
        if membership_id is None:
            raise WeightRecordUnavailableError(
                "The active farm membership ID is unavailable"
            )
        record_data = record.model_dump(mode="json", exclude_none=True)
        record_data["recorded_by_membership_id"] = membership_id
        try:
            row = self._repository.create(record_data)
        except WeightRecordDataAccessError as exc:
            raise WeightRecordUnavailableError from exc
        return WeightRecordResponse.model_validate(row)

    def _get_target_farm_id(
        self,
        target_query: WeightRecordTarget,
        farm_ids: list[str],
    ) -> str:
        if not farm_ids:
            raise WeightRecordTargetNotFoundError
        if target_query.animal_id is not None:
            try:
                target = self._animal_repository.get_by_id(
                    str(target_query.animal_id),
                    farm_ids,
                )
            except AnimalDataAccessError as exc:
                raise WeightRecordUnavailableError from exc
        else:
            animal_group_id = target_query.animal_group_id
            if animal_group_id is None:
                raise WeightRecordTargetNotFoundError
            try:
                target = self._animal_group_repository.get_by_id(
                    str(animal_group_id),
                    farm_ids,
                )
            except AnimalGroupDataAccessError as exc:
                raise WeightRecordUnavailableError from exc
        if target is None:
            raise WeightRecordTargetNotFoundError
        farm_id = target.get("farm_id")
        if not isinstance(farm_id, str):
            raise WeightRecordUnavailableError(
                "Weight-record target returned an invalid farm ID"
            )
        return farm_id
