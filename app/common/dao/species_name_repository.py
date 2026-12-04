import httpx
from postgrest.exceptions import APIError
from supabase import Client


class SpeciesNameDataAccessError(Exception):
    pass


class SpeciesNameRepository:
    def __init__(self, client: Client) -> None:
        self._client = client

    def get_species_name(self, species_id: int) -> str | None:
        try:
            response = (
                self._client.table("species")
                .select("species_name")
                .eq("species_id", species_id)
                .limit(1)
                .execute()
            )
        except (APIError, httpx.HTTPError) as exc:
            raise SpeciesNameDataAccessError from exc

        if not response.data:
            return None

        species_name = response.data[0].get("species_name")
        if not isinstance(species_name, str):
            raise SpeciesNameDataAccessError(
                "Species query returned an invalid species_name"
            )
        return species_name
