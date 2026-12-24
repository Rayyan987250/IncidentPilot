"""Phase 1: registry allowlist and frontmatter safety."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from app.rag.errors import DocumentNotAllowedError, FrontmatterError, RegistryError
from app.rag.ingestion.registry import (
    EXPECTED_DOCUMENT_COUNT,
    assert_ingest_path,
    load_approved_documents,
    load_registry,
    parse_frontmatter,
    repo_root,
)

FIXTURE_MD = """---
document_id: ARC-TEST-001
title: Test document
document_type: architecture
service:
  - payment-service
environment:
  - production
status: approved
---

# Body
"""


def _write_registry(root: Path, documents: list[dict], extra: dict | None = None) -> None:
    catalog = root / "data/documents/catalog"
    catalog.mkdir(parents=True)
    payload = {
        "status": "approved",
        "rag_root": "data/documents",
        "exclude_from_rag": ["data/scenarios"],
        "documents": documents,
    }
    if extra:
        payload.update(extra)
    (catalog / "document-registry.json").write_text(json.dumps(payload), encoding="utf-8")


def test_load_approved_corpus() -> None:
    snapshot, docs = load_approved_documents()
    assert snapshot.document_count == EXPECTED_DOCUMENT_COUNT
    assert len(docs) == EXPECTED_DOCUMENT_COUNT
    assert len({d.document_id for d in docs}) == EXPECTED_DOCUMENT_COUNT
    assert snapshot.registry_hash
    assert all(d.source_path.startswith("data/documents/") for d in docs)
    assert all(d.frontmatter.status == "approved" for d in docs)


def test_unregistered_document_rejected(tmp_path: Path) -> None:
    _write_registry(
        tmp_path,
        [
            {
                "document_id": "ARC-TEST-001",
                "path": "data/documents/architecture/ok.md",
                "document_type": "architecture",
                "informed_by": [],
            }
        ],
    )
    (tmp_path / "data/documents/architecture").mkdir(parents=True)
    (tmp_path / "data/documents/architecture/ok.md").write_text(FIXTURE_MD, encoding="utf-8")
    (tmp_path / "data/documents/architecture/extra.md").write_text(FIXTURE_MD, encoding="utf-8")
    snapshot = load_registry(tmp_path)
    registered = frozenset(e.path for e in snapshot.entries)
    with pytest.raises(DocumentNotAllowedError, match="not in the approved registry"):
        assert_ingest_path(
            "data/documents/architecture/extra.md",
            root=tmp_path,
            registered_paths=registered,
        )


def test_ground_truth_rejected() -> None:
    root = repo_root()
    snapshot = load_registry(root)
    registered = frozenset(e.path for e in snapshot.entries)
    with pytest.raises(DocumentNotAllowedError, match="excluded from RAG"):
        assert_ingest_path(
            "data/scenarios/ground_truth/IP-01-A.yaml",
            root=root,
            registered_paths=registered,
        )


def test_path_traversal_rejected() -> None:
    root = repo_root()
    with pytest.raises(DocumentNotAllowedError, match="path traversal"):
        assert_ingest_path(
            "data/documents/../../data/scenarios/ground_truth/IP-01-A.yaml",
            root=root,
        )


def test_absolute_path_rejected() -> None:
    with pytest.raises(DocumentNotAllowedError, match="relative path"):
        assert_ingest_path("/etc/passwd", root=repo_root())


def test_missing_document_rejected(tmp_path: Path) -> None:
    _write_registry(
        tmp_path,
        [
            {
                "document_id": "ARC-TEST-001",
                "path": "data/documents/architecture/missing.md",
                "document_type": "architecture",
                "informed_by": [],
            }
        ],
    )
    with pytest.raises(RegistryError, match="file is missing"):
        load_approved_documents(tmp_path)


def test_duplicate_document_id_rejected(tmp_path: Path) -> None:
    entry = {
        "document_id": "ARC-TEST-001",
        "path": "data/documents/architecture/a.md",
        "document_type": "architecture",
        "informed_by": [],
    }
    other = {
        **entry,
        "path": "data/documents/architecture/b.md",
    }
    _write_registry(tmp_path, [entry, other])
    with pytest.raises(RegistryError, match="duplicate document_id"):
        load_registry(tmp_path)


def test_invalid_frontmatter_rejected(tmp_path: Path) -> None:
    _write_registry(
        tmp_path,
        [
            {
                "document_id": "ARC-TEST-001",
                "path": "data/documents/architecture/ok.md",
                "document_type": "architecture",
                "informed_by": [],
            }
        ],
    )
    (tmp_path / "data/documents/architecture").mkdir(parents=True)
    (tmp_path / "data/documents/architecture/ok.md").write_text(
        (
            "---\ndocument_id: ARC-TEST-001\ntitle: X\n"
            "document_type: architecture\nstatus: draft\n---\n"
        ),
        encoding="utf-8",
    )
    with pytest.raises(FrontmatterError, match="status must be approved"):
        load_approved_documents(tmp_path)


def test_unknown_service_rejected() -> None:
    with pytest.raises(FrontmatterError, match="unknown service"):
        parse_frontmatter(
            """---
document_id: ARC-TEST-001
title: Test
document_type: architecture
service: [redis]
environment: [production]
status: approved
---
""",
            document_id="ARC-TEST-001",
        )


def test_catalog_helpers_not_registered() -> None:
    snapshot = load_registry()
    paths = {e.path for e in snapshot.entries}
    assert "data/documents/catalog/document-registry.json" not in paths
    assert "data/documents/catalog/documentation-coverage.md" not in paths
    assert "data/documents/catalog/scenario-document-mapping.md" not in paths


def test_copy_of_corpus_still_requires_registry(tmp_path: Path) -> None:
    """Even a copied ground-truth file under documents/ is rejected if unregistered."""
    dest = tmp_path / "data/documents/leaks/IP-01-A.yaml"
    dest.parent.mkdir(parents=True)
    src = repo_root() / "data/scenarios/ground_truth/IP-01-A.yaml"
    shutil.copy(src, dest)
    _write_registry(
        tmp_path,
        [
            {
                "document_id": "ARC-TEST-001",
                "path": "data/documents/architecture/ok.md",
                "document_type": "architecture",
                "informed_by": [],
            }
        ],
    )
    (tmp_path / "data/documents/architecture").mkdir(parents=True)
    (tmp_path / "data/documents/architecture/ok.md").write_text(FIXTURE_MD, encoding="utf-8")
    snapshot = load_registry(tmp_path)
    registered = frozenset(e.path for e in snapshot.entries)
    with pytest.raises(DocumentNotAllowedError):
        assert_ingest_path(
            "data/documents/leaks/IP-01-A.yaml",
            root=tmp_path,
            registered_paths=registered,
        )
