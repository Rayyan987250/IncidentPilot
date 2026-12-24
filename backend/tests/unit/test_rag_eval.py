from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from app.evaluation.dataset import (
    DEFAULT_GENERATION,
    DEFAULT_RETRIEVAL,
    assert_expected_documents_in_registry,
    load_eval_dataset,
)
from app.evaluation.metrics import (
    mean_reciprocal_rank,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
)
from app.evaluation.ragas_bridge import ragas_run_config, run_ragas_generation_eval
from app.evaluation.runner import compare_reports, evaluate_retrieval_dataset, evaluation_config
from app.rag.errors import DocumentNotAllowedError
from app.rag.ingestion.registry import assert_ingest_path, load_approved_documents, repo_root


def test_precision_recall_mrr_ndcg() -> None:
    retrieved = ["A", "X", "B"]
    relevant = {"A", "B", "C"}
    assert precision_at_k(retrieved, relevant, 2) == pytest.approx(0.5)
    assert recall_at_k(retrieved, relevant, 3) == pytest.approx(2 / 3)
    assert mean_reciprocal_rank(retrieved, relevant) == pytest.approx(1.0)
    assert mean_reciprocal_rank(["X", "Y"], relevant) == 0.0
    ndcg = ndcg_at_k(["A", "B"], {"A": 2, "B": 1}, 2)
    assert ndcg == pytest.approx(1.0)


def test_dataset_expected_ids_are_in_registry() -> None:
    retrieval = load_eval_dataset(DEFAULT_RETRIEVAL)
    generation = load_eval_dataset(DEFAULT_GENERATION)
    assert retrieval.dataset_version == generation.dataset_version == "rag-eval-v1"
    assert_expected_documents_in_registry(retrieval)
    assert_expected_documents_in_registry(generation)
    known = {d.document_id for d in load_approved_documents()[1]}
    for case in retrieval.cases:
        assert case.query.strip()
        assert set(case.expected_document_ids) <= known


def test_evaluation_data_is_not_ingestible() -> None:
    root = repo_root()
    with pytest.raises(DocumentNotAllowedError, match="excluded from RAG"):
        assert_ingest_path(
            "data/evaluation/rag/v1/retrieval-cases.yaml",
            root=root,
            registered_paths=frozenset(),
        )
    with pytest.raises(DocumentNotAllowedError, match="excluded from RAG"):
        assert_ingest_path(
            "data/scenarios/ground_truth/IP-01-A.yaml",
            root=root,
            registered_paths=frozenset(),
        )


def test_reproducible_evaluation_config() -> None:
    a = evaluation_config()
    b = evaluation_config()
    assert a == b
    assert a["rrf_k"] == 60
    assert a["reranker_id"] == "noop_v1"
    assert len(a["embedding_fingerprint"]) == 64


def test_failed_evaluation_case_recorded() -> None:
    current = {
        "dataset_version": "rag-eval-v1",
        "config": {"rrf_k": 60},
        "aggregate": {"rrf": {"mrr": 0.5, "recall@10": 0.4}},
    }
    baseline = {
        "dataset_version": "rag-eval-v1",
        "config": {"rrf_k": 60},
        "aggregate": {"rrf": {"mrr": 0.4, "recall@10": 0.5}},
    }
    cmp = compare_reports(current, baseline)
    assert cmp["quality_threshold"] is None
    assert cmp["deltas"]["rrf"]["mrr"] == pytest.approx(0.1)
    assert cmp["deltas"]["rrf"]["recall@10"] == pytest.approx(-0.1)


def test_ragas_default_is_skipped() -> None:
    result = run_ragas_generation_eval(
        [{"question": "q", "contexts": ["c"], "answer": "a", "ground_truth": "g"}],
        enabled=False,
    )
    assert result["status"] == "skipped"
    config = ragas_run_config()
    assert "faithfulness" in config["metrics"]
    assert config["note"]


def test_runner_records_failed_cases(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "app.evaluation.runner.get_active_version",
        lambda _s: SimpleNamespace(
            id="11111111-1111-1111-1111-111111111111",
            version_number=1,
            registry_hash="abc",
            chunk_count=1,
            document_count=39,
        ),
    )

    def boom(*_a, **_k):  # noqa: ANN001
        raise RuntimeError("index missing mid-run")

    monkeypatch.setattr("app.evaluation.runner.retrieve_with_trace", boom)
    report = evaluate_retrieval_dataset(session_factory=MagicMock(return_value=MagicMock()))
    assert report["failed_tests"]
    assert report["aggregate"]["n_ok"] == 0
    assert report["quality_threshold"] is None


def test_eval_files_live_outside_documents() -> None:
    root = repo_root()
    path = root / Path(DEFAULT_RETRIEVAL)
    assert "data/documents" not in path.as_posix()
    assert path.is_file()
