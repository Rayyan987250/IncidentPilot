"""Load versioned RAG eval datasets. These files are never ingested."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.config import ROOT_DIR
from app.rag.errors import RegistryError
from app.rag.ingestion.registry import EXPECTED_DOCUMENT_COUNT, load_approved_documents

EVAL_ROOT = Path("data/evaluation")
DEFAULT_RETRIEVAL = EVAL_ROOT / "rag/v1/retrieval-cases.yaml"
DEFAULT_GENERATION = EVAL_ROOT / "rag/v1/generation-cases.yaml"


class EvalCase(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    category: str
    query: str
    expected_document_ids: tuple[str, ...] = Field(min_length=1)
    relevance_grades: dict[str, int] = Field(default_factory=dict)
    filters: dict[str, str] | None = None
    reference_knowledge_points: tuple[str, ...] = ()
    reference_answer: str | None = None

    @field_validator("query")
    @classmethod
    def strip_query(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("query must not be empty")
        return text


class EvalDataset(BaseModel):
    model_config = ConfigDict(frozen=True)

    dataset_version: str
    kind: str
    notes: str = ""
    cases: tuple[EvalCase, ...] = Field(min_length=1)


def _repo_root() -> Path:
    return ROOT_DIR.resolve()


def load_eval_dataset(relative: Path | str) -> EvalDataset:
    path = _repo_root() / Path(relative)
    if not path.is_file():
        raise RegistryError(f"evaluation dataset missing: {relative}", code="eval_dataset_missing")
    payload: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return EvalDataset.model_validate(payload)


def assert_expected_documents_in_registry(dataset: EvalDataset) -> None:
    _snapshot, documents = load_approved_documents()
    known = {doc.document_id for doc in documents}
    if len(known) != EXPECTED_DOCUMENT_COUNT:
        raise RegistryError("registry document count mismatch", code="eval_registry_mismatch")
    missing: list[str] = []
    for case in dataset.cases:
        for document_id in case.expected_document_ids:
            if document_id not in known:
                missing.append(f"{case.id}:{document_id}")
        for document_id in case.relevance_grades:
            if document_id not in known:
                missing.append(f"{case.id}:grade:{document_id}")
    if missing:
        raise RegistryError(
            "eval expected documents are not in the RAG registry: " + ", ".join(missing),
            code="eval_expected_not_in_registry",
        )
