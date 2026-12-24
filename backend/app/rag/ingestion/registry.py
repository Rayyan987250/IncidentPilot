"""Registry-controlled document discovery. No recursive corpus walk. No embeddings."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import yaml

from app.core.config import ROOT_DIR
from app.rag.errors import DocumentNotAllowedError, FrontmatterError, RegistryError
from app.schemas.rag import (
    ApprovedDocument,
    DocumentFrontmatter,
    RegistryEntry,
    RegistrySnapshot,
)

REGISTRY_RELATIVE = Path("data/documents/catalog/document-registry.json")
RAG_ROOT = Path("data/documents")
FORBIDDEN_PREFIXES = (Path("data/scenarios"), Path("research"), Path("data/evaluation"))

ALLOWED_DOCUMENT_TYPES = frozenset(
    {"architecture", "company", "deployment", "policy", "postmortem", "runbook"}
)
ALLOWED_SERVICES = frozenset({"payment-service", "order-service", "notification-service"})
ALLOWED_ENVIRONMENTS = frozenset({"staging", "production"})
ALLOWED_STATUSES = frozenset({"approved"})

_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|$)", re.DOTALL)

EXPECTED_DOCUMENT_COUNT = 39


def repo_root() -> Path:
    return ROOT_DIR.resolve()


def registry_path(root: Path | None = None) -> Path:
    return (root or repo_root()) / REGISTRY_RELATIVE


def _as_tuple(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    if isinstance(value, list | tuple):
        out: list[str] = []
        for item in value:
            if not isinstance(item, str) or not item.strip():
                raise FrontmatterError("list metadata values must be non-empty strings")
            out.append(item)
        return tuple(out)
    raise FrontmatterError(f"expected string or list, got {type(value).__name__}")


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def assert_ingest_path(
    relative: str,
    *,
    root: Path,
    registered_paths: frozenset[str] | None = None,
) -> Path:
    """Reject traversal, scenarios, research, and unregistered paths."""
    if not relative or relative.startswith("/") or Path(relative).is_absolute():
        raise DocumentNotAllowedError("source path must be a relative path")
    normalized = Path(relative)
    if ".." in normalized.parts:
        raise DocumentNotAllowedError("path traversal is not allowed")
    resolved = (root / normalized).resolve()
    if not _is_relative_to(resolved, root):
        raise DocumentNotAllowedError("path escapes the repository root")
    posix = normalized.as_posix()
    for prefix in FORBIDDEN_PREFIXES:
        if posix == prefix.as_posix() or posix.startswith(prefix.as_posix() + "/"):
            raise DocumentNotAllowedError(f"path is excluded from RAG: {prefix.as_posix()}")
    rag_root = (root / RAG_ROOT).resolve()
    if not _is_relative_to(resolved, rag_root):
        raise DocumentNotAllowedError("path is outside data/documents/")
    if registered_paths is not None and posix not in registered_paths:
        raise DocumentNotAllowedError("document is not in the approved registry")
    return resolved


def load_registry(root: Path | None = None) -> RegistrySnapshot:
    base = (root or repo_root()).resolve()
    path = registry_path(base)
    if not path.is_file():
        raise RegistryError("document registry is missing", code="registry_missing")
    raw = path.read_bytes()
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RegistryError("document registry is not valid JSON") from exc
    if payload.get("status") != "approved":
        raise RegistryError("document registry is not approved")
    rag_root = payload.get("rag_root")
    if rag_root != RAG_ROOT.as_posix():
        raise RegistryError("registry rag_root must be data/documents")
    exclude = tuple(payload.get("exclude_from_rag") or [])
    if "data/scenarios" not in exclude:
        raise RegistryError("registry must exclude data/scenarios")
    documents = payload.get("documents")
    if not isinstance(documents, list) or not documents:
        raise RegistryError("registry documents list is empty")

    entries: list[RegistryEntry] = []
    seen_ids: set[str] = set()
    seen_paths: set[str] = set()
    for item in documents:
        if not isinstance(item, dict):
            raise RegistryError("registry document entry must be an object")
        doc_id = item.get("document_id")
        rel = item.get("path")
        doc_type = item.get("document_type")
        informed = item.get("informed_by") or []
        if not isinstance(doc_id, str) or not doc_id.strip():
            raise RegistryError("registry entry missing document_id")
        if doc_id in seen_ids:
            raise RegistryError(
                f"duplicate document_id in registry: {doc_id}",
                code="duplicate_document_id",
            )
        if not isinstance(rel, str) or not rel.strip():
            raise RegistryError(f"{doc_id}: missing path")
        if rel in seen_paths:
            raise RegistryError(f"duplicate path in registry: {rel}", code="duplicate_path")
        if not isinstance(doc_type, str) or doc_type not in ALLOWED_DOCUMENT_TYPES:
            raise RegistryError(f"{doc_id}: invalid document_type")
        if not isinstance(informed, list) or any(not isinstance(x, str) for x in informed):
            raise RegistryError(f"{doc_id}: informed_by must be a list of strings")
        assert_ingest_path(rel, root=base)
        seen_ids.add(doc_id)
        seen_paths.add(rel)
        entries.append(
            RegistryEntry(
                document_id=doc_id,
                path=rel,
                document_type=doc_type,
                informed_by=tuple(informed),
            )
        )

    if len(entries) != EXPECTED_DOCUMENT_COUNT and base == repo_root():
        raise RegistryError(
            f"expected {EXPECTED_DOCUMENT_COUNT} approved documents, found {len(entries)}",
            code="registry_count_mismatch",
        )

    digest = hashlib.sha256(raw).hexdigest()
    return RegistrySnapshot(
        rag_root=RAG_ROOT.as_posix(),
        exclude_from_rag=exclude,
        registry_hash=digest,
        document_count=len(entries),
        entries=tuple(entries),
    )


def parse_frontmatter(text: str, *, document_id: str) -> DocumentFrontmatter:
    match = _FRONTMATTER_RE.match(text)
    if not match:
        raise FrontmatterError(f"{document_id}: missing YAML frontmatter")
    try:
        data = yaml.safe_load(match.group(1))
    except yaml.YAMLError as exc:
        raise FrontmatterError(f"{document_id}: frontmatter is not valid YAML") from exc
    if not isinstance(data, dict):
        raise FrontmatterError(f"{document_id}: frontmatter must be a mapping")

    fm_id = data.get("document_id")
    title = data.get("title")
    doc_type = data.get("document_type")
    status = data.get("status")
    if fm_id != document_id:
        raise FrontmatterError(f"{document_id}: frontmatter document_id does not match registry")
    if not isinstance(title, str) or not title.strip():
        raise FrontmatterError(f"{document_id}: title is required")
    if doc_type not in ALLOWED_DOCUMENT_TYPES:
        raise FrontmatterError(f"{document_id}: invalid document_type")
    if status not in ALLOWED_STATUSES:
        raise FrontmatterError(f"{document_id}: status must be approved")

    services = _as_tuple(data.get("service"))
    environments = _as_tuple(data.get("environment"))
    bad_svc = [s for s in services if s not in ALLOWED_SERVICES]
    if bad_svc:
        raise FrontmatterError(f"{document_id}: unknown service {bad_svc[0]}")
    bad_env = [e for e in environments if e not in ALLOWED_ENVIRONMENTS]
    if bad_env:
        raise FrontmatterError(f"{document_id}: unknown environment {bad_env[0]}")

    version = data.get("version")
    knowledge = data.get("knowledge_class")
    if version is not None and not isinstance(version, str):
        raise FrontmatterError(f"{document_id}: version must be a string")
    if knowledge is not None and not isinstance(knowledge, str):
        raise FrontmatterError(f"{document_id}: knowledge_class must be a string")

    return DocumentFrontmatter(
        document_id=document_id,
        title=title.strip(),
        document_type=doc_type,
        status=status,
        service=services,
        environment=environments,
        version=version,
        knowledge_class=knowledge,
        tags=_as_tuple(data.get("tags")),
        related_documents=_as_tuple(data.get("related_documents")),
        informed_by=_as_tuple(data.get("informed_by")),
    )


def load_approved_documents(
    root: Path | None = None,
) -> tuple[RegistrySnapshot, tuple[ApprovedDocument, ...]]:
    base = (root or repo_root()).resolve()
    snapshot = load_registry(base)
    registered_paths = frozenset(e.path for e in snapshot.entries)
    approved: list[ApprovedDocument] = []
    for entry in snapshot.entries:
        abs_path = assert_ingest_path(entry.path, root=base, registered_paths=registered_paths)
        if not abs_path.is_file():
            raise RegistryError(f"{entry.document_id}: file is missing", code="document_missing")
        text = abs_path.read_text(encoding="utf-8")
        frontmatter = parse_frontmatter(text, document_id=entry.document_id)
        if frontmatter.document_type != entry.document_type:
            raise FrontmatterError(
                f"{entry.document_id}: document_type does not match registry"
            )
        approved.append(
            ApprovedDocument(
                document_id=entry.document_id,
                title=frontmatter.title,
                document_type=entry.document_type,
                source_path=entry.path,
                absolute_path=abs_path,
                service=frontmatter.service,
                environment=frontmatter.environment,
                frontmatter=frontmatter,
                registry_entry=entry,
            )
        )
    return snapshot, tuple(approved)
