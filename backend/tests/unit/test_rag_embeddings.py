from unittest.mock import MagicMock

import httpx
import pytest
from app.core.config import Settings
from app.rag.errors import EmbeddingError
from app.rag.ingestion.embeddings import embed_texts, embedding_fingerprint, validate_vectors
from app.rag.ingestion.pipeline import embed_chunks
from app.rag.persistence.models import EMBEDDING_DIMENSION
from app.schemas.rag import DocumentChunk


def _vec(fill: float = 0.01) -> list[float]:
    return [fill] * EMBEDDING_DIMENSION


def test_dimension_must_be_768() -> None:
    with pytest.raises(EmbeddingError, match="dimension"):
        validate_vectors([[0.1] * 8], expected_count=1)


def test_zero_vector_rejected() -> None:
    with pytest.raises(EmbeddingError, match="zero"):
        validate_vectors([[0.0] * EMBEDDING_DIMENSION], expected_count=1)


def test_non_finite_rejected() -> None:
    bad = _vec()
    bad[0] = float("nan")
    with pytest.raises(EmbeddingError, match="non-finite"):
        validate_vectors([bad], expected_count=1)


def test_count_mismatch() -> None:
    with pytest.raises(EmbeddingError, match="expected 2"):
        validate_vectors([_vec()], expected_count=2)


def test_fingerprint_stable() -> None:
    a = embedding_fingerprint(model="embeddinggemma")
    b = embedding_fingerprint(model="embeddinggemma")
    c = embedding_fingerprint(model="other")
    assert a == b
    assert a != c
    assert len(a) == 64


def test_ollama_down_raises() -> None:
    settings = Settings(ollama_base_url="http://127.0.0.1:9", rag_embed_max_retries=1)
    client = MagicMock()
    client.post.side_effect = httpx.ConnectError("down")
    with pytest.raises(EmbeddingError) as exc:
        embed_texts(["hello"], settings=settings, client=client)
    assert exc.value.code == "ollama_unavailable"


def test_http_error_retries_then_fails() -> None:
    settings = Settings(rag_embed_max_retries=2)
    client = MagicMock()
    client.post.side_effect = httpx.HTTPStatusError(
        "500",
        request=httpx.Request("POST", "http://x"),
        response=httpx.Response(500),
    )
    with pytest.raises(EmbeddingError):
        embed_texts(["hello"], settings=settings, client=client)
    assert client.post.call_count == 2


def _chunk(doc_id: str, index: int) -> DocumentChunk:
    return DocumentChunk(
        document_id=doc_id,
        document_type="architecture",
        title="T",
        source_path="data/documents/x.md",
        chunk_index=index,
        content="body",
        embedding_input="input",
        token_count=1,
        embedding_input_token_count=1,
        section_title="S",
        heading_path=("S",),
        source_start_line=1,
        source_end_line=2,
        content_hash="a" * 64,
        source_hash="b" * 64,
        normalized_content_hash="c" * 64,
        chunking_strategy="hierarchical_markdown_v1",
    )


def test_partial_embed_failure_fails_closed() -> None:
    chunks = [_chunk("DOC-A", 0), _chunk("DOC-B", 0)]

    def embed_fn(texts: list[str]) -> list[list[float]]:
        if "fail" in str(texts):
            raise RuntimeError("boom")
        return [_vec() for _ in texts]

    chunks[1] = chunks[1].model_copy(update={"embedding_input": "fail this"})
    with pytest.raises(EmbeddingError):
        embed_chunks(chunks, embed_fn=embed_fn, batch_size=1)
