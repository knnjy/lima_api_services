import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from app.common.dao.species_name_repository import SpeciesNameRepository


class SpeciesNameRepositoryTests(unittest.TestCase):
    def test_get_species_name_returns_name_for_id(self) -> None:
        query = Mock()
        for method in ("select", "eq", "limit"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(
            data=[{"species_name": "Cattle"}]
        )
        client = Mock()
        client.table.return_value = query

        name = SpeciesNameRepository(client).get_species_name(1)

        self.assertEqual(name, "Cattle")
        client.table.assert_called_once_with("species")
        query.select.assert_called_once_with("species_name")
        query.eq.assert_called_once_with("species_id", 1)
        query.limit.assert_called_once_with(1)

    def test_get_species_name_returns_none_when_species_is_missing(self) -> None:
        query = Mock()
        for method in ("select", "eq", "limit"):
            getattr(query, method).return_value = query
        query.execute.return_value = SimpleNamespace(data=[])
        client = Mock()
        client.table.return_value = query

        self.assertIsNone(SpeciesNameRepository(client).get_species_name(999))
