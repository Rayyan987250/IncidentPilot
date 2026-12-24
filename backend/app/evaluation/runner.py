"""Retrieval evaluation runner. Records baseline metrics without quality gates."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.session import SyncSessionLocal
from app.evaluation.dataset import (
    DEFAULT_GENERATION,
    DEFAULT_RETRIEVAL,
    EvalDataset,
    assert_expected_documents_in_registry,
    load_eval_dataset,
)
from app.evaluation.metrics import (
    context_precision,
    context_recall,
    mean,
    mean_reciprocal_rank,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
)
from app.evaluation.ragas_bridge import ragas_run_config, run_ragas_generation_eval
from app.rag.context.assemble import assemble_knowledge_context
from app.rag.errors import RetrievalError
from app.rag.ingestion.embeddings import embedding_fingerprint
from app.rag.persistence.lifecycle import PIPELINE_VERSION, get_active_version
from app.rag.retrieval.service import retrieve_with_trace
from app.schemas.rag import RetrievalFilters


def evaluation_config(settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    return {
        "pipeline_version": PIPELINE_VERSION,
        "embedding_model": cfg.ollama_embed_model,
        "embedding_fingerprint": embedding_fingerprint(model=cfg.ollama_embed_model),
        "dense_k": cfg.rag_dense_candidate_count,
        "keyword_k": cfg.rag_keyword_candidate_count,
        "rrf_k": cfg.rag_rrf_k,
        "fused_top_k": cfg.rag_fused_top_k,
        "reranker_id": "noop_v1",
        "context_target_tokens": cfg.rag_context_target_tokens,
        "context_max_tokens": cfg.rag_context_max_tokens,
        "max_chunks_per_document": cfg.rag_max_chunks_per_document,
        "tokenizer": "incidentpilot_regex_v1",
        "fts_config": "simple",
        "distance": "cosine",
    }


def _filters(raw: dict[str, str] | None) -> RetrievalFilters | None:
    if not raw:
        return None
    return RetrievalFilters(
        document_type=raw.get("document_type"),
        service=raw.get("service"),
        environment=raw.get("environment"),
    )


def _stage_metrics(
    retrieved: tuple[str, ...],
    relevant: set[str],
    grades: dict[str, int],
) -> dict[str, float]:
    numeric = {key: float(val) for key, val in grades.items()} or {doc: 1.0 for doc in relevant}
    return {
        "precision@5": precision_at_k(retrieved, relevant, 5),
        "precision@10": precision_at_k(retrieved, relevant, 10),
        "recall@5": recall_at_k(retrieved, relevant, 5),
        "recall@10": recall_at_k(retrieved, relevant, 10),
        "mrr": mean_reciprocal_rank(retrieved, relevant),
        "ndcg@10": ndcg_at_k(retrieved, numeric, 10),
    }


def evaluate_retrieval_dataset(
    *,
    dataset: EvalDataset | None = None,
    settings: Settings | None = None,
    session_factory: sessionmaker[Session] | None = None,
    embed_query_fn: Any | None = None,
) -> dict[str, Any]:
    cfg = settings or get_settings()
    ds = dataset or load_eval_dataset(DEFAULT_RETRIEVAL)
    assert_expected_documents_in_registry(ds)
    config = evaluation_config(cfg)
    per_query: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []

    index_meta: dict[str, Any] = {}
    session = (session_factory or SyncSessionLocal)()
    try:
        active = get_active_version(session)
        if active is None:
            raise RetrievalError("no active RAG index", code="no_active_index", status_code=503)
        index_meta = {
            "index_version_id": str(active.id),
            "index_version_number": active.version_number,
            "registry_hash": active.registry_hash,
            "chunk_count": active.chunk_count,
            "document_count": active.document_count,
        }
    finally:
        session.close()

    for case in ds.cases:
        relevant = set(case.expected_document_ids)
        grades = dict(case.relevance_grades)
        try:
            trace = retrieve_with_trace(
                case.query.strip(),
                filters=_filters(case.filters),
                settings=cfg,
                session_factory=session_factory,
                embed_query_fn=embed_query_fn,
            )
            context = assemble_knowledge_context(trace.result, settings=cfg)
            cited = tuple(p.citation.document_id for p in context.passages)
            unique_cited: list[str] = []
            for doc_id in cited:
                if doc_id not in unique_cited:
                    unique_cited.append(doc_id)
            row = {
                "id": case.id,
                "category": case.category,
                "status": "ok",
                "retrieval_status": trace.result.status,
                "context_status": context.status,
                "stages": {
                    "dense": _stage_metrics(trace.dense_document_ids, relevant, grades),
                    "keyword": _stage_metrics(trace.keyword_document_ids, relevant, grades),
                    "rrf": _stage_metrics(trace.fused_document_ids, relevant, grades),
                    "rerank": _stage_metrics(trace.fused_document_ids, relevant, grades),
                    "context": {
                        **_stage_metrics(tuple(unique_cited), relevant, grades),
                        "context_precision": context_precision(unique_cited, relevant),
                        "context_recall": context_recall(unique_cited, relevant),
                    },
                },
                "retrieved_document_ids": list(trace.fused_document_ids),
                "cited_document_ids": unique_cited,
            }
            per_query.append(row)
        except Exception as exc:
            failed.append({"id": case.id, "error": f"{type(exc).__name__}: {exc}"})
            per_query.append({"id": case.id, "category": case.category, "status": "failed"})

    aggregate = _aggregate([row for row in per_query if row.get("status") == "ok"])
    return {
        "kind": "retrieval",
        "dataset_version": ds.dataset_version,
        "config": config,
        "index": index_meta,
        "per_query": per_query,
        "aggregate": aggregate,
        "failed_tests": failed,
        "quality_threshold": None,
        "note": "No pass/fail quality gate. This is a baseline measurement.",
    }


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    stages = ("dense", "keyword", "rrf", "rerank", "context")
    out: dict[str, Any] = {}
    for stage in stages:
        keys = (
            "precision@5",
            "precision@10",
            "recall@5",
            "recall@10",
            "mrr",
            "ndcg@10",
        )
        extra = ("context_precision", "context_recall") if stage == "context" else ()
        stage_out: dict[str, float] = {}
        for key in (*keys, *extra):
            values = [
                float(row["stages"][stage][key])
                for row in rows
                if key in row.get("stages", {}).get(stage, {})
            ]
            stage_out[key] = round(mean(values), 4)
        out[stage] = stage_out
    out["n_ok"] = len(rows)
    return out


def evaluate_generation_dataset(
    *,
    enabled_ragas: bool = False,
    settings: Settings | None = None,
) -> dict[str, Any]:
    ds = load_eval_dataset(DEFAULT_GENERATION)
    assert_expected_documents_in_registry(ds)
    samples = [
        {
            "question": case.query.strip(),
            "contexts": [],
            "answer": "",
            "ground_truth": (case.reference_answer or "").strip(),
            "id": case.id,
        }
        for case in ds.cases
    ]
    ragas = run_ragas_generation_eval(samples, enabled=enabled_ragas, settings=settings)
    return {
        "kind": "generation",
        "dataset_version": ds.dataset_version,
        "config": ragas_run_config(settings),
        "ragas": ragas,
        "n_cases": len(ds.cases),
        "note": (
            "Generation answers come from the investigation workflow (Phase 10). "
            "This report records dataset identity and RAGAS configuration "
            "only unless --ragas is set."
        ),
        "quality_threshold": None,
    }


def compare_reports(current: dict[str, Any], baseline: dict[str, Any]) -> dict[str, Any]:
    """Record metric deltas. Does not fail on lower scores."""
    deltas: dict[str, Any] = {}
    cur_agg = current.get("aggregate") or {}
    base_agg = baseline.get("aggregate") or {}
    for stage, metrics in cur_agg.items():
        if not isinstance(metrics, dict):
            continue
        prior = base_agg.get(stage) or {}
        stage_delta = {}
        for key, value in metrics.items():
            if (
                key in prior
                and isinstance(value, (int, float))
                and isinstance(prior[key], (int, float))
            ):
                stage_delta[key] = round(float(value) - float(prior[key]), 4)
        if stage_delta:
            deltas[stage] = stage_delta
    return {
        "dataset_version": current.get("dataset_version"),
        "baseline_dataset_version": baseline.get("dataset_version"),
        "config_changed": current.get("config") != baseline.get("config"),
        "deltas": deltas,
        "quality_threshold": None,
    }
