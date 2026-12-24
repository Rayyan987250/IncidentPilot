"""RAG CLI: validate | check-embeddings | ingest | versions | validate-index."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import SyncSessionLocal
from app.evaluation.investigation import evaluate_investigation_dataset
from app.evaluation.report import write_report
from app.evaluation.runner import (
    compare_reports,
    evaluate_generation_dataset,
    evaluate_retrieval_dataset,
)
from app.rag.context.assemble import assemble_knowledge_context
from app.rag.errors import RagError
from app.rag.ingestion.embeddings import embedding_fingerprint, probe_embedding_model
from app.rag.ingestion.pipeline import ingest_approved_index
from app.rag.ingestion.registry import EXPECTED_DOCUMENT_COUNT, load_approved_documents
from app.rag.persistence.lifecycle import PIPELINE_VERSION, get_active_version
from app.rag.persistence.models import EMBEDDING_DIMENSION, RagIndexVersion, RagIngestionRun
from app.rag.retrieval.service import retrieve
from app.schemas.rag import RetrievalFilters


def _print(payload: dict[str, Any]) -> int:
    print(json.dumps(payload, indent=2, default=str))
    return 0


def cmd_validate(_args: argparse.Namespace) -> int:
    snapshot, documents = load_approved_documents()
    return _print(
        {
            "ok": True,
            "document_count": len(documents),
            "expected": EXPECTED_DOCUMENT_COUNT,
            "registry_hash": snapshot.registry_hash,
            "document_ids": [d.document_id for d in documents],
        }
    )


def cmd_check_embeddings(_args: argparse.Namespace) -> int:
    probe = probe_embedding_model()
    if not probe["compatible_with_index"]:
        print(json.dumps(probe, indent=2), file=sys.stderr)
        return 1
    return _print({"ok": True, **probe})


def cmd_ingest(args: argparse.Namespace) -> int:
    result = ingest_approved_index(activate=not args.no_activate)
    return _print({"ok": True, **result})


def cmd_versions(_args: argparse.Namespace) -> int:
    session = SyncSessionLocal()
    try:
        versions = session.scalars(
            select(RagIndexVersion).order_by(RagIndexVersion.version_number)
        ).all()
        runs = session.scalars(
            select(RagIngestionRun).order_by(RagIngestionRun.started_at.desc())
        ).all()
        return _print(
            {
                "pipeline_version": PIPELINE_VERSION,
                "versions": [
                    {
                        "id": str(v.id),
                        "version_number": v.version_number,
                        "status": v.status.value,
                        "document_count": v.document_count,
                        "chunk_count": v.chunk_count,
                        "embedding_model": v.embedding_model,
                        "embedding_dimension": v.embedding_dimension,
                        "fingerprint": v.embedding_config_fingerprint,
                        "registry_hash": v.registry_hash,
                    }
                    for v in versions
                ],
                "recent_runs": [
                    {
                        "id": str(r.id),
                        "status": r.status.value,
                        "index_version_id": str(r.index_version_id) if r.index_version_id else None,
                        "error_details": r.error_details,
                    }
                    for r in runs[:10]
                ],
            }
        )
    finally:
        session.close()


def cmd_validate_index(_args: argparse.Namespace) -> int:
    settings = get_settings()
    session = SyncSessionLocal()
    try:
        active = get_active_version(session)
        digest = active.embedding_model_digest if active is not None else None
    finally:
        session.close()
    expected_fp = embedding_fingerprint(model=settings.ollama_embed_model, digest=digest)
    session = SyncSessionLocal()
    try:
        active = get_active_version(session)
        if active is None:
            return _print({"ok": False, "reason": "no_active_index"})
        mismatches: list[str] = []
        if active.embedding_dimension != EMBEDDING_DIMENSION:
            mismatches.append("dimension")
        if active.embedding_config_fingerprint != expected_fp:
            mismatches.append("fingerprint")
        if active.document_count != EXPECTED_DOCUMENT_COUNT:
            mismatches.append("document_count")
        if active.chunk_count < 1:
            mismatches.append("chunk_count")
        ok = not mismatches
        payload = {
            "ok": ok,
            "version_id": str(active.id),
            "version_number": active.version_number,
            "status": active.status.value,
            "mismatches": mismatches,
            "embedding_model": active.embedding_model,
            "embedding_dimension": active.embedding_dimension,
            "expected_fingerprint": expected_fp,
            "stored_fingerprint": active.embedding_config_fingerprint,
            "embedding_model_digest": active.embedding_model_digest,
            "digest_recorded": bool(active.embedding_model_digest),
        }
        print(json.dumps(payload, indent=2))
        return 0 if ok else 1
    finally:
        session.close()


def _filters(args: argparse.Namespace) -> RetrievalFilters:
    return RetrievalFilters(
        document_type=args.document_type,
        service=args.service,
        environment=args.environment,
    )


def cmd_retrieve(args: argparse.Namespace) -> int:
    from app.observability.tracing import rag_span

    with rag_span("rag.request", {"rag.operation": "retrieve"}):
        result = retrieve(args.query, filters=_filters(args))
    return _print({"ok": True, **result.model_dump()})


def cmd_context(args: argparse.Namespace) -> int:
    from app.observability.tracing import rag_span

    with rag_span("rag.request", {"rag.operation": "context"}):
        retrieval = retrieve(args.query, filters=_filters(args))
        context = assemble_knowledge_context(retrieval)
    return _print({"ok": True, **context.model_dump()})


def cmd_evaluate(args: argparse.Namespace) -> int:
    retrieval = evaluate_retrieval_dataset()
    r_json, r_md = write_report("rag-retrieval-baseline-v1", retrieval)
    generation = evaluate_generation_dataset(enabled_ragas=args.ragas)
    g_json, g_md = write_report("rag-generation-baseline-v1", generation)
    comparison = None
    if args.compare:
        baseline = json.loads(Path(args.compare).read_text(encoding="utf-8"))
        comparison = compare_reports(retrieval, baseline)
    return _print(
        {
            "ok": True,
            "retrieval_report": str(r_json),
            "retrieval_markdown": str(r_md),
            "generation_report": str(g_json),
            "generation_markdown": str(g_md),
            "failed_tests": retrieval.get("failed_tests"),
            "aggregate": retrieval.get("aggregate"),
            "generation": generation.get("ragas"),
            "comparison": comparison,
        }
    )


def cmd_evaluate_investigation(args: argparse.Namespace) -> int:
    payload = evaluate_investigation_dataset(live=bool(args.live))
    stem = "investigation-live-v1" if args.live else "investigation-baseline-v1"
    json_path, md_path = write_report(stem, payload)
    return _print(
        {
            "ok": True,
            "report": str(json_path),
            "markdown": str(md_path),
            "aggregate": payload.get("aggregate"),
            "failed_tests": payload.get("failed_tests"),
        }
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="incidentpilot-rag")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate").set_defaults(func=cmd_validate)
    sub.add_parser("check-embeddings").set_defaults(func=cmd_check_embeddings)
    ingest = sub.add_parser("ingest")
    ingest.add_argument(
        "--no-activate",
        action="store_true",
        help="Leave a validated candidate inactive (debug only).",
    )
    ingest.set_defaults(func=cmd_ingest)
    sub.add_parser("versions").set_defaults(func=cmd_versions)
    sub.add_parser("validate-index").set_defaults(func=cmd_validate_index)
    retrieve_p = sub.add_parser("retrieve")
    retrieve_p.add_argument("--query", required=True)
    retrieve_p.add_argument("--document-type")
    retrieve_p.add_argument("--service")
    retrieve_p.add_argument("--environment")
    retrieve_p.set_defaults(func=cmd_retrieve)
    context_p = sub.add_parser("context")
    context_p.add_argument("--query", required=True)
    context_p.add_argument("--document-type")
    context_p.add_argument("--service")
    context_p.add_argument("--environment")
    context_p.set_defaults(func=cmd_context)
    evaluate_p = sub.add_parser("evaluate")
    evaluate_p.add_argument(
        "--ragas",
        action="store_true",
        help="Call RAGAS LLM-as-judge (not used by default pytest).",
    )
    evaluate_p.add_argument(
        "--compare",
        help="Path to a previous retrieval JSON report for delta-only comparison.",
    )
    evaluate_p.set_defaults(func=cmd_evaluate)
    eval_inv = sub.add_parser("evaluate-investigation")
    eval_inv.add_argument(
        "--live",
        action="store_true",
        help="Score the Qwen3 planner with live RAG retrieval. Default pytest stays heuristic.",
    )
    eval_inv.set_defaults(func=cmd_evaluate_investigation)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except RagError as exc:
        print(json.dumps({"ok": False, "code": exc.code, "error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
