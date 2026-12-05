import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.Chatbot.utils.knowledge_base import (
    KnowledgeBaseUnavailableError,
    retrieve_knowledge,
)


class KnowledgeBaseTests(unittest.TestCase):
    def test_retrieves_matching_rows_and_labels_synthetic_data(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            dataset_directory = Path(temporary_directory) / "swine"
            dataset_directory.mkdir()
            (dataset_directory / "metadata.json").write_text(
                json.dumps(
                    {
                        "files": {
                            "farms.csv": {
                                "status": "synthetic",
                                "source": "generated examples",
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            (dataset_directory / "farms.csv").write_text(
                "province,estimated_total_swine\n"
                "Pampanga,20\n"
                "Tarlac,30\n",
                encoding="utf-8",
            )

            with patch(
                "app.Chatbot.utils.knowledge_base.KNOWLEDGE_BASE_ROOT",
                Path(temporary_directory),
            ):
                context = retrieve_knowledge("How many pigs in Pampanga?")

        self.assertIn("Pampanga", context)
        self.assertIn('"estimated_total_swine": "20"', context)
        self.assertIn("fictional example records", context)
        self.assertNotIn("Tarlac", context)

    def test_reports_when_no_rows_match(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            dataset_directory = Path(temporary_directory) / "swine"
            dataset_directory.mkdir()
            (dataset_directory / "inventory.csv").write_text(
                "province,inventory_heads\nPampanga,20\n",
                encoding="utf-8",
            )

            with patch(
                "app.Chatbot.utils.knowledge_base.KNOWLEDGE_BASE_ROOT",
                Path(temporary_directory),
            ):
                context = retrieve_knowledge("What is the weather?")

        self.assertIn("No rows matched this request", context)
        self.assertIn("inventory.csv", context)

    def test_retrieves_curated_dataset_by_filename_without_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            dataset_directory = Path(temporary_directory) / "swine"
            dataset_directory.mkdir()
            (dataset_directory / "housing_biosecurity.csv").write_text(
                "topic,recommended_practice,source\n"
                "Pen design,Improve pig housing and biosecurity,DA-BAFS\n",
                encoding="utf-8",
            )
            (dataset_directory / "diseases.csv").write_text(
                "disease,prevention\n"
                "ASF,Biosecurity and report suspected cases\n",
                encoding="utf-8",
            )

            with patch(
                "app.Chatbot.utils.knowledge_base.KNOWLEDGE_BASE_ROOT",
                Path(temporary_directory),
            ):
                context = retrieve_knowledge("How can I improve pig housing?")

        self.assertIn("Dataset: housing_biosecurity.csv", context)
        self.assertNotIn("Dataset: diseases.csv", context)
        self.assertIn("Status: curated_reference", context)
        self.assertIn("DA-BAFS", context)

    def test_retrieves_relevant_sections_from_text_datasets(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            dataset_directory = Path(temporary_directory) / "Swine"
            dataset_directory.mkdir()
            (dataset_directory / "nutrition.txt").write_text(
                "FEEDING\n"
                "Provide pigs with clean water and stage-appropriate feed.\n\n"
                "HOUSING\n"
                "Keep housing dry and well ventilated.\n",
                encoding="utf-8",
            )

            with patch(
                "app.Chatbot.utils.knowledge_base.KNOWLEDGE_BASE_ROOT",
                Path(temporary_directory),
            ):
                context = retrieve_knowledge("pig feeding")

        self.assertIn("nutrition.txt", context)
        self.assertIn("stage-appropriate feed", context)
        self.assertNotIn("Keep housing dry", context)

    def test_missing_knowledge_base_is_an_explicit_error(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            missing_directory = Path(temporary_directory) / "missing"

            with patch(
                "app.Chatbot.utils.knowledge_base.KNOWLEDGE_BASE_ROOT",
                missing_directory,
            ):
                with self.assertRaises(KnowledgeBaseUnavailableError):
                    retrieve_knowledge("How many pigs?")
