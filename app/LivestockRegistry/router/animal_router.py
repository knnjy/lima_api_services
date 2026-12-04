from fastapi import APIRouter, status

from app.LivestockRegistry.controllers.animal_controller import AnimalController
from app.LivestockRegistry.dto.animal_response import (
    AnimalCatalogResponse,
    AnimalDetailsResponse,
    AnimalLifecycleHistoryItem,
    AnimalListResponse,
    AnimalResponse,
)
from app.LivestockRegistry.dto.species_animal_counts import (
    AnimalSpeciesCountResponse,
)

router = APIRouter(prefix="/me/animals", tags=["animals"])
animal_controller = AnimalController()

router.add_api_route(
    "/{farm_id}/catalog",
    animal_controller.catalog_by_farm,
    methods=["GET"],
    response_model=AnimalCatalogResponse,
)
router.add_api_route(
    "/{farm_id}/species-counts",
    animal_controller.get_species_counts,
    methods=["GET"],
    response_model=AnimalSpeciesCountResponse,
)
router.add_api_route(
    "/{farm_id}/species/{species_id}",
    animal_controller.list_animals,
    methods=["GET"],
    response_model=AnimalListResponse,
)
router.add_api_route(
    "",
    animal_controller.create_animal,
    methods=["POST"],
    response_model=AnimalResponse,
    status_code=status.HTTP_201_CREATED,
)
router.add_api_route(
    "/id/{animal_id}",
    animal_controller.get_animal,
    methods=["GET"],
    response_model=AnimalDetailsResponse,
)
router.add_api_route(
    "/{animal_id}/lifecycle-events",
    animal_controller.create_lifecycle_event,
    methods=["POST"],
    response_model=AnimalLifecycleHistoryItem,
    status_code=status.HTTP_201_CREATED,
)
router.add_api_route(
    "/{animal_id}",
    animal_controller.update_animal,
    methods=["PATCH"],
    response_model=AnimalResponse,
)
router.add_api_route(
    "/{animal_id}",
    animal_controller.delete_animal,
    methods=["DELETE"],
    status_code=status.HTTP_204_NO_CONTENT,
)