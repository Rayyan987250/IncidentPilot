"""Optional RAGAS adapter. LLM-as-judge is not ground truth."""

from __future__ import annotations

from typing import Any

from app.core.config import Settings, get_settings

RAGAS_METRICS = (
    "faithfulness",
    "answer_relevancy",
    "context_precision",
    "context_recall",
)


def ragas_run_config(settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    return {
        "library": "ragas",
        "metrics": list(RAGAS_METRICS),
        "evaluator_model": cfg.ollama_chat_model,
        "embedding_model": cfg.ollama_embed_model,
        "note": "LLM-based evaluation is not ground truth. Default pytest does not call RAGAS.",
    }


def run_ragas_generation_eval(
    samples: list[dict[str, Any]],
    *,
    enabled: bool = False,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Run RAGAS only when explicitly enabled. Never ingest samples."""
    config = ragas_run_config(settings)
    if not enabled:
        return {
            "status": "skipped",
            "reason": "ragas_disabled",
            "config": config,
            "n_samples": len(samples),
        }
    if not samples:
        return {"status": "skipped", "reason": "no_samples", "config": config, "n_samples": 0}
    try:
        from ragas import evaluate
        from ragas.dataset_schema import EvaluationDataset, SingleTurnSample
        from ragas.metrics import answer_relevancy, context_precision, context_recall, faithfulness
    except Exception as exc:  # noqa: BLE001 — optional dependency path
        return {
            "status": "skipped",
            "reason": f"ragas_import_failed:{type(exc).__name__}",
            "config": config,
        }
    dataset = EvaluationDataset(
        samples=[
            SingleTurnSample(
                user_input=row["question"],
                retrieved_contexts=row.get("contexts") or [],
                response=row.get("answer") or "",
                reference=row.get("ground_truth") or "",
            )
            for row in samples
        ]
    )
    try:
        result = evaluate(
            dataset,
            metrics=[faithfulness, answer_relevancy, context_precision, context_recall],
        )
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "failed",
            "reason": f"{type(exc).__name__}: {exc}",
            "config": config,
        }
    if hasattr(result, "to_pandas"):
        scores = result.to_pandas().mean(numeric_only=True).to_dict()
    else:
        scores = {}
    return {"status": "ok", "config": config, "scores": scores, "n_samples": len(samples)}
