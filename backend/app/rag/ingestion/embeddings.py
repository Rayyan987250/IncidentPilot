"""EmbeddingGemma via Ollama. Query and documents share this adapter."""

from __future__ import annotations

import hashlib
import json
import math
import time
from collections.abc import Sequence

import httpx

from app.core.config import Settings, get_settings
from app.rag.errors import EmbeddingError
from app.rag.ingestion.chunking import CHUNKING_STRATEGY, build_embedding_input
from app.rag.ingestion.tokenize import TOKENIZER_NAME
from app.rag.persistence.models import DISTANCE_METRIC_COSINE, EMBEDDING_DIMENSION

EMBEDDING_PROVIDER = "ollama"
INPUT_TEMPLATE_ID = "document_type_title_section_v1"


def embedding_fingerprint(
    *,
    model: str,
    dimension: int = EMBEDDING_DIMENSION,
    digest: str | None = None,
) -> str:
    payload = {
        "provider": EMBEDDING_PROVIDER,
        "model": model,
        "digest": digest or "",
        "dimension": dimension,
        "distance": DISTANCE_METRIC_COSINE,
        "input_template": INPUT_TEMPLATE_ID,
        "tokenizer": TOKENIZER_NAME,
        "chunking_strategy": CHUNKING_STRATEGY,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def validate_vectors(
    vectors: Sequence[Sequence[float]],
    *,
    expected_count: int,
    dimension: int = EMBEDDING_DIMENSION,
) -> list[list[float]]:
    if len(vectors) != expected_count:
        raise EmbeddingError(
            f"expected {expected_count} vectors, received {len(vectors)}",
            code="embedding_count_mismatch",
        )
    out: list[list[float]] = []
    for index, vector in enumerate(vectors):
        if len(vector) != dimension:
            raise EmbeddingError(
                f"vector {index} has dimension {len(vector)}, expected {dimension}",
                code="embedding_dimension_mismatch",
            )
        values = [float(x) for x in vector]
        if any(not math.isfinite(x) for x in values):
            raise EmbeddingError(
                f"vector {index} contains non-finite values",
                code="embedding_non_finite",
            )
        if all(x == 0.0 for x in values):
            raise EmbeddingError(
                "zero vector is not allowed",
                code="embedding_zero_vector",
            )
        out.append(values)
    return out


def embed_texts(
    texts: Sequence[str],
    *,
    settings: Settings | None = None,
    client: httpx.Client | None = None,
) -> list[list[float]]:
    if not texts:
        return []
    from app.observability.metrics import record_embedding
    from app.observability.tracing import rag_span

    cfg = settings or get_settings()
    started = time.perf_counter()
    with rag_span(
        "rag.embed_batch",
        {"rag.batch_size": len(texts), "rag.model": cfg.ollama_embed_model},
    ):
        try:
            vectors = _embed_texts_inner(texts, settings=cfg, client=client)
            record_embedding(
                status="ok",
                duration_s=time.perf_counter() - started,
                batch_size=len(texts),
            )
            return vectors
        except Exception:
            record_embedding(
                status="error",
                duration_s=time.perf_counter() - started,
                batch_size=len(texts),
            )
            raise


def _embed_texts_inner(
    texts: Sequence[str],
    *,
    settings: Settings,
    client: httpx.Client | None = None,
) -> list[list[float]]:
    cfg = settings
    url = f"{cfg.ollama_url_for_runtime().rstrip('/')}/api/embed"
    payload = {"model": cfg.ollama_embed_model, "input": list(texts)}
    last_error: Exception | None = None
    owns_client = client is None
    http = client or httpx.Client(timeout=120.0)
    try:
        for attempt in range(cfg.rag_embed_max_retries):
            try:
                response = http.post(url, json=payload)
                response.raise_for_status()
                body = response.json()
            except (httpx.HTTPError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt + 1 >= cfg.rag_embed_max_retries:
                    break
                time.sleep(0.25 * (2**attempt))
                continue
            raw = body.get("embeddings", body.get("embedding"))
            if not isinstance(raw, list) or not raw:
                raise EmbeddingError("Ollama embed response missing embeddings")
            if isinstance(raw[0], (int, float)):
                raw = [raw]
            return validate_vectors(raw, expected_count=len(texts))
    finally:
        if owns_client:
            http.close()
    raise EmbeddingError(
        f"Ollama embeddings failed: {type(last_error).__name__ if last_error else 'unknown'}",
        code="ollama_unavailable",
    ) from last_error


def embed_query(query: str, *, settings: Settings | None = None) -> list[float]:
    vectors = embed_texts([query], settings=settings)
    return vectors[0]


def fetch_model_digest(model: str, *, settings: Settings | None = None) -> str | None:
    cfg = settings or get_settings()
    url = f"{cfg.ollama_url_for_runtime().rstrip('/')}/api/tags"
    try:
        with httpx.Client(timeout=5.0) as client:
            response = client.get(url)
            response.raise_for_status()
            models = response.json().get("models") or []
    except (httpx.HTTPError, json.JSONDecodeError, ValueError):
        return None
    wanted = model.split(":")[0]
    for item in models:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("model") or "")
        if name == model or name.startswith(f"{wanted}:"):
            digest = item.get("digest")
            return str(digest) if digest else None
    return None


def probe_embedding_model(settings: Settings | None = None) -> dict[str, object]:
    cfg = settings or get_settings()
    vector = embed_query("IncidentPilot embedding probe", settings=cfg)
    return {
        "provider": EMBEDDING_PROVIDER,
        "model": cfg.ollama_embed_model,
        "dimension": len(vector),
        "digest": fetch_model_digest(cfg.ollama_embed_model, settings=cfg),
        "fingerprint": embedding_fingerprint(
            model=cfg.ollama_embed_model,
            digest=fetch_model_digest(cfg.ollama_embed_model, settings=cfg),
        ),
        "compatible_with_index": len(vector) == EMBEDDING_DIMENSION,
        "input_template": INPUT_TEMPLATE_ID,
        "build_embedding_input_example": build_embedding_input(
            document_id="EXAMPLE",
            document_type="architecture",
            title="Example",
            heading_path=("Section",),
            content="probe",
        ).split("\n")[0],
    }
