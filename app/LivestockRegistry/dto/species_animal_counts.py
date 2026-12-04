from pydantic import BaseModel


class SpeciesAnimalCount(BaseModel):
    species_id: int
    animal_count: int


class AnimalSpeciesCountResponse(BaseModel):
    data: list[SpeciesAnimalCount]
    total_animal_count: int


class SpeciesAnimalGroupCount(BaseModel):
    species_id: int
    animal_count: int
    animal_group_count: int


class AnimalGroupSpeciesCountResponse(BaseModel):
    data: list[SpeciesAnimalGroupCount]
    total_animal_count: int
    total_animal_group_count: int
