from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from app.rag.errors import RetrievalError
from app.rag.persistence.models import EMBEDDING_DIMENSION
from app.rag.retrieval.filters import validate_filters
from app.rag.retrieval.rrf import fuse_ranks
from app.rag.retrieval.service import retrieve, retrieve_async
from app.schemas.rag import RetrievalFilters


def test_rrf_prefers_items_in_both_lists() -> None:
    a, b, c = uuid4(), uuid4(), uuid4()
    hits = fuse_ranks([a, b], [c, a], k=60, top_n=10)
    assert hits[0].chunk_id == a
    assert hits[0].dense_rank == 1
    assert hits[0].keyword_rank == 2
    assert hits[0].score == pytest.approx(1 / 61 + 1 / 62)


def test_rrf_deduplicates_within_a_branch() -> None:
    a, b = uuid4(), uuid4()
    hits = fuse_ranks([a, a, b], [], k=60, top_n=10)
    assert [h.chunk_id for h in hits] == [a, b]
    assert hits[0].dense_rank == 1


def test_invalid_filters_rejected() -> None:
    with pytest.raises(RetrievalError) as exc:
        validate_filters(RetrievalFilters(service="redis"))
    assert exc.value.code == "invalid_filter"


def test_empty_query_rejected() -> None:
    with pytest.raises(RetrievalError) as exc:
        retrieve("   ")
    assert exc.value.code == "empty_query"


def test_no_active_index(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.rag.retrieval.service.get_active_version", lambda _s: None)
    session = MagicMock()
    with pytest.raises(RetrievalError) as exc:
        retrieve(
            "checkout timeouts",
            session_factory=MagicMock(return_value=session),
            embed_query_fn=lambda _q: [0.1] * EMBEDDING_DIMENSION,
        )
    assert exc.value.code == "no_active_index"
    session.close.assert_called()


def _chunk(document_id: str, content: str):
    doc = SimpleNamespace(
        document_id=document_id,
        title=document_id,
        document_type="architecture",
        source_path=f"data/documents/{document_id}.md",
        service=["payment-service", "order-service"],
        environment=["production"],
    )
    return SimpleNamespace(
        id=uuid4(),
        document=doc,
        content=content,
        section_title="Overview",
        heading_path=["Overview"],
        chunk_index=0,
        source_start_line=1,
        source_end_line=4,
    )


def _active():
    return SimpleNamespace(
        id=uuid4(),
        version_number=1,
        embedding_dimension=EMBEDDING_DIMENSION,
    )


def test_partial_branch_failure_still_returns_other_branch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    version = _active()
    payment = _chunk("ARC-PAY", "payment timeout")
    monkeypatch.setattr("app.rag.retrieval.service.get_active_version", lambda _s: version)

    def dense_fail(*_a, **_k):  # noqa: ANN001
        raise RuntimeError("hnsw down")

    def keyword_ok(*_a, **_k):  # noqa: ANN001
        return [payment]

    result = retrieve(
        "payment timeout",
        session_factory=MagicMock(return_value=MagicMock()),
        embed_query_fn=lambda _q: [0.1] * EMBEDDING_DIMENSION,
        dense_search_fn=dense_fail,
        keyword_search_fn=keyword_ok,
    )
    assert result.status == "degraded"
    assert result.dense_candidate_count == 0
    assert result.keyword_candidate_count == 1
    assert result.chunks[0].document_id == "ARC-PAY"
    assert result.chunks[0].keyword_rank == 1
    assert result.chunks[0].dense_rank is None


def test_both_branches_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.rag.retrieval.service.get_active_version", lambda _s: _active())

    def boom(*_a, **_k):  # noqa: ANN001
        raise RuntimeError("down")

    with pytest.raises(RetrievalError) as exc:
        retrieve(
            "payment timeout",
            session_factory=MagicMock(return_value=MagicMock()),
            embed_query_fn=lambda _q: [0.1] * EMBEDDING_DIMENSION,
            dense_search_fn=boom,
            keyword_search_fn=boom,
        )
    assert exc.value.code == "retrieval_failed"


def test_ranking_and_duplicate_fusion(monkeypatch: pytest.MonkeyPatch) -> None:
    version = _active()
    shared = _chunk("ARC-SHARED", "shared")
    only_dense = _chunk("ARC-DENSE", "dense")
    only_kw = _chunk("ARC-KW", "keyword")
    monkeypatch.setattr("app.rag.retrieval.service.get_active_version", lambda _s: version)
    result = retrieve(
        "shared",
        session_factory=MagicMock(return_value=MagicMock()),
        embed_query_fn=lambda _q: [0.1] * EMBEDDING_DIMENSION,
        dense_search_fn=lambda *_a, **_k: [shared, only_dense],
        keyword_search_fn=lambda *_a, **_k: [shared, only_kw],
    )
    assert result.status == "ok"
    assert result.chunks[0].document_id == "ARC-SHARED"
    assert result.chunks[0].dense_rank == 1
    assert result.chunks[0].keyword_rank == 1
    ids = [c.document_id for c in result.chunks]
    assert ids.count("ARC-SHARED") == 1
    assert result.fused_candidate_count == 3


def test_insufficient_context(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.rag.retrieval.service.get_active_version", lambda _s: _active())
    result = retrieve(
        "zzzz-no-match",
        session_factory=MagicMock(return_value=MagicMock()),
        embed_query_fn=lambda _q: [0.1] * EMBEDDING_DIMENSION,
        dense_search_fn=lambda *_a, **_k: [],
        keyword_search_fn=lambda *_a, **_k: [],
    )
    assert result.status == "insufficient_context"
    assert result.chunks == ()


@pytest.mark.asyncio
async def test_retrieve_async_uses_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.rag.retrieval.service.get_active_version", lambda _s: _active())
    result = await retrieve_async(
        "payment",
        session_factory=MagicMock(return_value=MagicMock()),
        embed_query_fn=lambda _q: [0.1] * EMBEDDING_DIMENSION,
        dense_search_fn=lambda *_a, **_k: [],
        keyword_search_fn=lambda *_a, **_k: [],
    )
    assert result.query == "payment"
