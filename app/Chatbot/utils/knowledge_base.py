import csv
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path


logger = logging.getLogger(__name__)

KNOWLEDGE_BASE_ROOT = (
    Path(__file__).resolve().parents[3]
    / "resources"
    / "datasets"
    / "knowledgeBase"
)
MAX_MATCHES_PER_FILE = 5
MAX_CONTEXT_ROWS = 12

_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
_STOP_WORDS = {
    "a",
    "about",
    "and",
    "are",
    "can",
    "do",
    "does",
    "for",
    "from",
    "how",
    "i",
    "in",
    "is",
    "it",
    "me",
    "of",
    "on",
    "period",
    "please",
    "pig",
    "pigs",
    "piglet",
    "piglets",
    "swine",
    "hog",
    "hogs",
    "pork",
    "livestock",
    "philippine",
    "philippines",
    "tell",
    "the",
    "this",
    "to",
    "what",
    "when",
    "where",
    "which",
    "who",
    "with",
    "you",
}


class KnowledgeBaseUnavailableError(Exception):
    pass


@dataclass
class _MatchedDataset:
    status: str
    source: str
    rows: list[dict[str, str]] = field(default_factory=list)


def retrieve_knowledge(prompt: str) -> str:
    """Read local CSV and text datasets and return relevant content."""
    if not KNOWLEDGE_BASE_ROOT.is_dir():
        raise KnowledgeBaseUnavailableError(
            "The local livestock knowledge base directory is missing"
        )

    dataset_paths = sorted(
        list(KNOWLEDGE_BASE_ROOT.rglob("*.csv"))
        + list(KNOWLEDGE_BASE_ROOT.rglob("*.txt"))
    )
    if not dataset_paths:
        raise KnowledgeBaseUnavailableError(
            "The local livestock knowledge base contains no CSV or text datasets"
        )

    query_terms = _query_terms(prompt)
    matched_datasets: dict[Path, _MatchedDataset] = {}
    ranked_rows: list[tuple[int, Path, dict[str, str]]] = []
    available_datasets: list[str] = []

    for dataset_path in dataset_paths:
        try:
            metadata = _read_metadata(dataset_path.parent / "metadata.json")
            if dataset_path.suffix.lower() == ".csv":
                with dataset_path.open(
                    encoding="utf-8-sig", newline=""
                ) as dataset_file:
                    reader = csv.DictReader(dataset_file)
                    if reader.fieldnames is None:
                        raise KnowledgeBaseUnavailableError(
                            f"Dataset has no CSV header: {dataset_path.name}"
                        )
                    fieldnames = reader.fieldnames
                    rows = list(reader)
            else:
                text = dataset_path.read_text(encoding="utf-8-sig")
                rows = [
                    {"content": section.strip()}
                    for section in re.split(r"\n\s*\n", text)
                    if section.strip()
                ]
                fieldnames = ["content"]
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, csv.Error) as exc:
            logger.exception("Could not read livestock knowledge-base dataset")
            raise KnowledgeBaseUnavailableError(
                f"Could not read knowledge-base dataset: {dataset_path.name}"
            ) from exc

        file_descriptions = metadata.get("files", {})
        if not isinstance(file_descriptions, dict):
            raise KnowledgeBaseUnavailableError(
                f"Dataset metadata 'files' must be an object: {dataset_path.name}"
            )
        file_metadata = file_descriptions.get(dataset_path.name, {})
        if not isinstance(file_metadata, dict):
            raise KnowledgeBaseUnavailableError(
                f"Dataset metadata entry must be an object: {dataset_path.name}"
            )
        status = file_metadata.get("status", "curated_reference")
        source = file_metadata.get(
            "source",
            "See the row's source field and the dataset README.txt.",
        )
        available_datasets.append(
            f"{dataset_path.name} ({status}; {source})"
        )

        dataset_name = " ".join(
            dataset_path.relative_to(KNOWLEDGE_BASE_ROOT)
            .with_suffix("")
            .parts
        )
        matches = _rank_rows(rows, fieldnames, query_terms, dataset_name)
        if not matches:
            continue

        matched_datasets[dataset_path] = _MatchedDataset(
            status=status,
            source=source,
        )
        ranked_rows.extend(
            (score, dataset_path, row)
            for score, row in matches[:MAX_MATCHES_PER_FILE]
        )

    if not ranked_rows:
        return (
            "No rows matched this request. Available datasets: "
            + "; ".join(available_datasets)
        )

    ranked_rows.sort(key=lambda match: match[0], reverse=True)
    minimum_score = ranked_rows[0][0] - 2
    selected_count = 0
    for score, dataset_path, row in ranked_rows:
        if score < minimum_score:
            break
        dataset = matched_datasets[dataset_path]
        selected_rows = dataset.rows
        if len(selected_rows) >= MAX_MATCHES_PER_FILE:
            continue
        selected_rows.append(row)
        selected_count += 1
        if selected_count >= MAX_CONTEXT_ROWS:
            break

    sections: list[str] = []
    for dataset_path, dataset in matched_datasets.items():
        selected_rows = dataset.rows
        if not selected_rows:
            continue
        section = [
            f"Dataset: {dataset_path.name}",
            f"Status: {dataset.status}",
            f"Source: {dataset.source}",
        ]
        if dataset.status == "curated_reference":
            section.append(
                "Dataset note: curated educational/reference material from "
                "public sources, not a single official government microdata "
                "release. See README.txt for dataset-wide caveats."
            )
        if dataset.status == "synthetic":
            section.append(
                "Warning: these are fictional example records, not real farm "
                "observations, survey data, or market prices."
            )
        section.extend(
            json.dumps(row, ensure_ascii=False, sort_keys=True)
            for row in selected_rows
        )
        sections.append("\n".join(section))

    return "\n\n".join(sections)


def _read_metadata(path: Path) -> dict:
    try:
        with path.open(encoding="utf-8") as metadata_file:
            metadata = json.load(metadata_file)
    except FileNotFoundError:
        return {}
    if not isinstance(metadata, dict):
        raise KnowledgeBaseUnavailableError(
            f"Dataset metadata must be a JSON object: {path.name}"
        )
    return metadata


def _query_terms(prompt: str) -> set[str]:
    return {
        token
        for token in _TOKEN_PATTERN.findall(prompt.lower())
        if token not in _STOP_WORDS
    }


def _rank_rows(
    rows: list[dict[str, str]],
    fieldnames: list[str],
    query_terms: set[str],
    dataset_name: str,
) -> list[tuple[int, dict[str, str]]]:
    matches: list[tuple[int, dict[str, str]]] = []
    header_terms = set(_TOKEN_PATTERN.findall(" ".join(fieldnames).lower()))
    dataset_terms = set(_TOKEN_PATTERN.findall(dataset_name.lower()))

    for row in rows:
        value_terms = set(
            _TOKEN_PATTERN.findall(
                " ".join(value or "" for value in row.values()).lower()
            )
        )
        value_score = len(query_terms.intersection(value_terms))
        header_score = len(query_terms.intersection(header_terms))
        dataset_score = len(query_terms.intersection(dataset_terms))
        score = 4 * value_score + 2 * header_score + 3 * dataset_score
        if score:
            matches.append((score, row))

    return sorted(matches, key=lambda match: match[0], reverse=True)
