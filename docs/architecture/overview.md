# Architecture overview

IncidentPilot is a **modular monolith**. One FastAPI process, one LlamaIndex Workflow, one PostgreSQL database with pgvector.

## Simulated domain

Fictional e-commerce platform:

- Payment Service
- Order Service
- Notification Service

Investigations combine operational documents, structured telemetry, and read-only diagnostic tools. Reports must separate observed facts from hypotheses.

## Storage

PostgreSQL stores application data, operational telemetry, RAG chunks/embeddings, and evidence records. pgvector provides dense retrieval. PostgreSQL full-text search (`simple` + sanitized OR `to_tsquery`) supports keyword retrieval. There is no second vector database.

## Inference

Ollama on the Mac host:

- Chat: `OLLAMA_CHAT_MODEL` (default `qwen3:4b`)
- Embeddings: `OLLAMA_EMBED_MODEL` (default `embeddinggemma`)

The same embedding model must be used for indexing and query.

## Observability

Arize Phoenix on `localhost:6006`. OpenTelemetry exports OTLP HTTP traces to `/v1/traces`. Investigation and RAG stages emit explicit spans. Traces must contain synthetic data only.

## Explicit non-goals for MVP

Qdrant, Redis, Celery, Kubernetes, LangGraph, multi-agent swarms, autonomous remediation, unrestricted SQL/shell tools.
