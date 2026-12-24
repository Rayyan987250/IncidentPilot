# IncidentPilot full-system audit

- Date: 2026-12-24
- Scope: functional, integration, architecture, and reliability audit of the running lab system
- Mode: investigation only. No source, config, schema, corpus, index, telemetry, or model changes.
- Running services used: FastAPI `http://127.0.0.1:8000`, NiceGUI `http://127.0.0.1:8080`, Phoenix `http://127.0.0.1:6006`
- Live `POST /v1/investigations` with a real scenario was **not** executed in this audit. Earlier process logs show two successful POSTs on the current API process; those response bodies were not captured here.

Inspection is not treated as a successful test. Verdicts use PASS / PARTIAL / FAIL / NOT VERIFIED.

---

## Section 1 — Executive summary

IncidentPilot currently starts and serves a lab console and API. PostgreSQL, Ollama, and Phoenix health endpoints respond. The approved RAG snapshot is active (39 documents, 138 chunks, EmbeddingGemma 768). Ten read-only diagnostic tools read synthetic ShopSphere files and do not invent missing telemetry.

The investigation path that actually runs is **not** the approved Qwen3 reasoning loop. Live planning uses `HeuristicPlanner`. Retrieved knowledge is assembled with `[K#]` citations, then dropped from the API result except for status and the first three citation IDs. The planner does not use passage text. Root-cause logic is an overflow threshold (`shopsphere_db_pool_connections` overflow ≥ 10). The recorded investigation baseline aligned 2 of 9 cases.

The system is safe enough for cautious lab inspection: tools are allowlisted and read-only, ground-truth paths are blocked, and reports are validated for citation/evidence IDs. It is **not** ready for a controlled demonstration of family-level root-cause analysis, and it is **not** production-ready.

### Main strengths

- Modular monolith matches the stack lock: FastAPI, NiceGUI, one LlamaIndex Workflow, PostgreSQL + pgvector, host Ollama.
- RAG persistence is Alembic-owned. Live schema matches `rag_documents`, `rag_chunks`, `rag_index_versions`, `rag_ingestion_runs`. Active index fingerprint matches current embedding config.
- Hybrid retrieval code exists (dense + FTS + RRF `k=60`, NoOp reranker, 3000/4000 token budget).
- Diagnostic tools are read-only, path-guarded, and return `unknown` instead of invented files.
- Report validation is enforced in code for `[K#]` / `EVD-*` IDs, unsupported confirmed/likely RCA, leak markers, and a small remediation phrase list.
- Unit tests and Ruff currently pass.

### Most serious problems

1. Live investigation does not call Qwen3. Planning, hypotheses, and RCA are heuristic.
2. RAG knowledge is retrieved, then unused for planning and RCA, and omitted from the investigation API payload.
3. Diagnostic summaries drop fields needed to distinguish IP-01 mechanisms. The planner then treats overflow as the only likely RCA.
4. Keyword/FTS retrieval scored 0.0 on the recorded retrieval baseline. A live investigation-style query returned `keyword_count=0`.
5. Phoenix `/healthz` is healthy, but OTLP export to `localhost:6006` fails. Investigation and tool spans are not implemented.
6. Console Knowledge Base cannot resolve `[K#]` to documents because the API does not return citation metadata or passages.

### Readiness

| Question | Assessment |
| --- | --- |
| Ready for manual testing of UI/API wiring? | Yes, with known contract and planner defects. Do not treat results as grounded RCA. |
| Ready for a controlled demonstration of investigation quality? | No. |
| Production-ready? | No. |

---

## Section 2 — Repository and architecture map

### Important directories

| Path | Purpose | Status |
| --- | --- | --- |
| `backend/app/` | Application package | Implemented |
| `backend/app/api/` | FastAPI routes and investigation runner | Implemented |
| `backend/app/console/` | NiceGUI console | Implemented |
| `backend/app/core/` | Settings, errors, logging | Implemented |
| `backend/app/rag/` | Registry, ingest, retrieval, context, lifecycle, CLI | Implemented |
| `backend/app/workflows/` | Single investigation Workflow. There is no `backend/app/workflow/`. | Implemented |
| `backend/app/investigation/` | Context, evidence, planner, report validation | Implemented; live planner is heuristic |
| `backend/app/tools/` | Allowlisted read-only adapters | Implemented |
| `backend/app/db/` | Async/sync engines | Implemented |
| `backend/app/evaluation/` | Offline retrieval/investigation scoring, optional RAGAS | Implemented; RAGAS not executed |
| `backend/app/observability/` | Phoenix register, RAG spans, redaction | Partial |
| `backend/app/prompts/` | Unused investigation system prompt | Placeholder for live path |
| `backend/app/schemas/` | Pydantic contracts | Implemented |
| `backend/alembic/` | `0001_enable_pgvector`, `0002_rag_schema` | Implemented |
| `backend/tests/` | Unit + integration | Implemented; some integration tests are unsafe for this audit |
| `frontend/` | README + NiceGUI shim | Shim only |
| `data/documents/` | Approved RAG corpus | Present; not modified |
| `data/scenarios/` | Synthetic telemetry, catalog, ground truth | Present; not modified |
| `data/evaluation/` | Retrieval/investigation eval datasets | Present; not modified |
| `research/` | Notes and references | Not used at runtime |
| `docs/` | Architecture, setup, evaluation reports | Present; `docs/audits/` created for this report |
| `scripts/` | Environment/DB/Ollama checks | Present |
| `.github/workflows/ci.yml` | Ruff + unit tests | Present |
| `.cursor/rules/`, `AGENTS.md` | Agent rules | Present; bootstrap text is stale relative to later phases |

### Main modules

| Module | Responsibility | Called by | Reads / writes | Status |
| --- | --- | --- | --- | --- |
| `app.main` | FastAPI app, CORS, Phoenix lifespan | uvicorn | none | Implemented |
| `app.api.health` | Liveness and dependency checks | console, operators | Postgres, Ollama `/api/tags`, Phoenix `/healthz` | Implemented |
| `app.api.investigations` | Scenario/tool lists, investigation POST | console | workflow | Implemented |
| `app.api.investigation_service` | Async RAG then workflow | investigations route | retrieve_async | Implemented |
| `app.workflows.investigation` | Intake, RAG, tool rounds, report | API, eval, unit tests | telemetry via tools; RAG | Implemented |
| `app.investigation.planner.HeuristicPlanner` | Keyword tool selection and RCA | live workflow | ledger samples | Implemented, limited |
| `app.rag.retrieval.service` | Active-index hybrid retrieve | API, CLI, tests | Postgres + Ollama embed | Implemented |
| `app.rag.context.assemble` | Dedupe, NoOp rerank, `[K#]` | workflow | retrieval result | Implemented |
| `app.tools.adapters` | File-backed observations | execute | `data/scenarios/` | Implemented, lossy summaries |
| `app.console.ui` | Operator UI | browser | FastAPI only | Implemented |
| `app.evaluation.*` | Offline scoring | CLI / unit eval test | GT + workflow | Implemented |

### Dead, unused, or duplicate pieces

- `llama-index-llms-ollama`, `llama-index-embeddings-ollama`, `llama-index-vector-stores-postgres`, and `llama-index-readers-file` are imported by `tests/unit/test_imports.py` and otherwise unused by application code. Persistence is custom, not `PGVectorStore`.
- `app.prompts.investigation.SYSTEM_INSTRUCTIONS` is unused by the live workflow.
- `frontend/console.py` is a shim around `app.console.ui`.
- `docs/architecture/overview.md` still describes Phase 0.
- `docs/demo-scenarios/README.md` is still a placeholder.
- `AGENTS.md` still says later phases must not be implemented unless asked. Those phases were later requested; the rule file was not updated.

### Architecture diagram

```mermaid
flowchart LR
  Browser[NiceGUI console :8080] --> API[FastAPI :8000]
  API --> WF[InvestigationWorkflow]
  WF --> RAG[Hybrid retrieve + assemble]
  RAG --> PG[(PostgreSQL + pgvector)]
  RAG --> OllamaE[Ollama EmbeddingGemma]
  WF --> Planner[HeuristicPlanner]
  Planner --> Tools[10 read-only tools]
  Tools --> Tel[data/scenarios telemetry]
  WF --> Report[validate_incident_report]
  Report --> API
  API --> Browser
  WF -.-> Qwen[Qwen3 chat: configured, unused]
  API -.-> Phoenix[Phoenix UI :6006]
  API -.-> OTLP[OTLP export currently failing]
```

---

## Section 3 — Complete execution flow

1. **NiceGUI intake.** Operator selects a scenario ID, types a description, optional service/environment/severity/window/context. Empty description is blocked in the browser (`Scenario and description are required.`). Time windows come from `datetime-local` and are sent as naive strings.
2. **HTTP client.** `app.console.client.create_investigation` POSTs JSON to `/v1/investigations` with a 180s timeout.
3. **API validation.** `IncidentRequest` plus `build_investigation_context` reject unknown scenarios, empty descriptions, and non-allowlisted service/environment/severity. Missing FastAPI fields return 422 with the default `detail` payload.
4. **RAG.** `retrieve_for_api` embeds the description with EmbeddingGemma, searches the active snapshot, fuses with RRF, and assembles knowledge. Any exception becomes empty knowledge with `retrieval_failed`.
5. **Workflow intake.** `InvestigationWorkflow.intake` builds context and loads knowledge. Default live planner is `HeuristicPlanner`.
6. **Planning.** Round 0 maps description keywords to at most four tools. Knowledge text is ignored. Request time windows are not copied onto tool arguments.
7. **Tool execution.** Allowlist and forbidden argument keys are enforced. Tools read files under `data/scenarios/` and write `EVD-TOOL-NNNN` records.
8. **Stop.** `HeuristicPlanner` stops at `round_index >= 1`. The approved three-round cap exists, but the live planner uses one diagnostic round.
9. **RCA.** Overflow ≥ 10 on any replica → `likely`. Otherwise successful telemetry → `inconclusive`. Missing all telemetry → `insufficient_data`. Hypotheses stay empty.
10. **Validation.** `validate_incident_report` checks citation and evidence IDs, unsupported RCA, leak markers, and remediation phrases. It does not check that the RCA sentence is actually supported by the cited observations.
11. **API response.** `InvestigationResult` includes request, context, `knowledge_status`, evidence, hypotheses, outcome, limitations, rounds, and report. It does **not** include `KnowledgeContext` passages, titles, or source paths.
12. **Console render.** Outcome, report summary, RCA, citation IDs, evidence IDs, truncated observations, and limitations are shown. Context, request metadata, original evidence IDs, timestamps, service/environment, report `observed_symptoms` / `weakened_or_contradicted` / report limitations, and knowledge passages are omitted.

---

## Section 4 — Component-by-component audit

### Frontend

Verified in the running console without submitting an investigation:

- Overview loaded: 9 scenarios, 10 tools, 0 session investigations, dependencies ok.
- New Investigation form rendered, scenario defaulted to `IP-01-A`.
- Empty submit stayed client-side.
- Investigations, Evidence Explorer, Knowledge Base empty states rendered.
- Evaluation page correctly states that scores are not served by the API.
- Observability page showed dependency ok and Phoenix URL.
- Settings showed API URL, console bind, `qwen3:4b`, `embeddinggemma`, Phoenix URL.
- Theme toggle switched light/dark.

Defects:

- Result rendering discards several backend fields (see Section 3).
- Knowledge Base cannot show document titles or paths.
- 422 responses use `body.get("error", body)`, so FastAPI `detail` lists can be shown raw.
- Settings display `qwen3:4b` even though live investigation does not call it.
- Session history is in-memory only, as documented.

Console investigation result rendering after a live run remains **NOT VERIFIED** in this audit.

### API

Live OpenAPI paths: `/health`, `/health/dependencies`, `/v1/scenarios`, `/v1/tools`, `/v1/investigations`.

| Endpoint | Input | Output | Errors | Contract vs console |
| --- | --- | --- | --- | --- |
| `GET /health` | none | `{status, service}` | none | Console treats this as API liveness |
| `GET /health/dependencies` | none | overall + checks | degraded if a check fails | Used by Overview and Observability |
| `GET /v1/scenarios` | none | 9 IDs | none | Used to populate the form |
| `GET /v1/tools` | none | 10 tools, `read_only: true` | none | Count only on Overview |
| `POST /v1/investigations` | `IncidentRequest` | `InvestigationResult` | 400 investigation errors; 422 schema errors | Console expects `error` key |

Verified live:

- `/health` → 200 `ok`
- `/health/dependencies` → postgres, ollama, phoenix `ok`
- unknown scenario → 400 `unknown_scenario`
- empty description → 400 `invalid_request`
- missing description → 422 FastAPI `detail`
- non-allowlisted service → 400 `invalid_request`

`/health` does not check dependencies. `/health/dependencies` checks Ollama reachability, not whether `qwen3:4b` or `embeddinggemma` exist. There is no `RequestValidationError` handler, so 422 bodies differ from application errors.

A successful live investigation response body was **NOT VERIFIED** in this audit.

### RAG

Approved architecture vs implementation:

| Decision | Live state |
| --- | --- |
| EmbeddingGemma 768 | Active index `embeddinggemma`, dimension 768, fingerprint match |
| Qwen3 reasoning | Configured, not invoked |
| PostgreSQL + pgvector + FTS | Present; HNSW + GIN indexes exist |
| Hybrid + RRF k=60 | Implemented |
| NoOp reranker | Implemented (`noop_v1`) |
| Versioned snapshots | One active version, number 1 |
| Candidate validation before activation | Implemented in lifecycle code; not re-executed |
| Previous active retained on failed activation | Implemented in code; not re-executed |
| `[K#]` vs `EVD-*` | Separated in RAG and report validators |
| GT/eval excluded from ingest | Registry forbids `data/scenarios` and `data/evaluation`. Live DB has 0 scenario/eval paths. |

Live read-only retrieval against the active index:

| Query | dense | keyword | fused | context |
| --- | --- | --- | --- | --- |
| `payment service timeout` | 20 | 4 | 10 | ready, K1–K9 |
| `Checkout latency and QueuePool timeouts on payment-service.` | 20 | 0 | 10 | ready, K1–K8 |
| `SQLAlchemy pool overflow` | 20 | 1 | 10 | ready, K1–K6 |

Recorded retrieval baseline: dense and RRF metrics are non-zero; keyword P@K/R@K/MRR/nDCG are all 0.0. `plainto_tsquery('simple', query)` ANDs terms, which explains empty keyword hits on longer investigation text.

Other RAG notes:

- Live chunks: 138, none missing embeddings, no duplicate `(document, content_hash)` pairs, no placeholder document hashes.
- `persist_documents` initially writes `"0"*64` hashes, then fills them from the first chunk. Current active rows are filled.
- Embedding fingerprint currently stores an empty digest. Model digest on the active row is `NULL`.
- Concurrent retrieval during activation was not tested.
- Ingest/reindex was not run.

### Database

Read-only inspection:

- Tables: `alembic_version`, `rag_chunks`, `rag_documents`, `rag_index_versions`, `rag_ingestion_runs`
- Alembic revision: `0002_rag_schema`
- pgvector: `1.0.0`
- Active index: version 1, 39 documents, 138 chunks, one succeeded ingestion run
- Unique active-index constraint exists in migration `0002_rag_schema.py`

IncidentPilot Postgres is separate from ShopSphere telemetry files. Investigation evidence is not persisted; it lives in the workflow result and console session.

Not verified: migration replay, failed-activation rollback, concurrent activation.

### Ollama

`GET /api/tags` listed `embeddinggemma:latest`, `qwen3:4b`, `gemma3:4b`, `nomic-embed-text:latest`. Models were not pulled.

Embedding calls from live retrieve succeeded (`POST /api/embed` 200). Chat/Qwen3 invocation is absent from application code. `/health/dependencies` would still report Ollama ok if the chat model were missing, as long as `/api/tags` responds.

Embedding adapter: 120s timeout, 3 retries, dimension/NaN/zero-vector checks. Chat timeout/retry/JSON handling is unimplemented because chat is unused.

### Workflow

Implemented stages: intake, validation, context, RAG, heuristic planning, allowlist, tool execution, ledger, report validation, API response.

Missing or unused stages: Qwen3 planning, hypothesis evaluation by a model, knowledge-conditioned RCA, live multi-round investigation.

Live planner stops after one round. Scripted unit tests can exercise the three-round cap. Duplicate tool calls are skipped. Tool `ToolError` becomes a limitation and the round continues. There is no per-tool timeout beyond the 180s workflow timeout. `execute_tool` runs synchronously inside the async step.

Ground truth is not passed into the workflow. Evaluation loads GT only in the evaluator process.

### Diagnostic tools

Live `GET /v1/tools` returned 10 tools, all `read_only: true`:

| Tool | Family | Source | Useful output | Main limitation |
| --- | --- | --- | --- | --- |
| `query_payment_db_pool` | payment | `payment-db-pool.prom` | latest pool gauges + derived sum | last sample only |
| `query_pg_stat_activity` | payment | `pg-stat-activity.json` | backend/state/user counts | drops query, wait, application_name, query_start |
| `query_payorbis_metrics` | payment | `payorbis.prom` | latest PayOrbis gauges | last sample only |
| `query_provider_charges` | payment | `provider.json` | charge lookups | none beyond file presence |
| `query_http_metrics` | general | `http.prom` | latest HTTP metrics | last sample only |
| `query_service_logs` | general | `{service}.jsonl` | match count + 5-line preview | default service `payment-service`; naive windows crash |
| `query_rabbitmq_queues` | order | `rabbitmq.json` | latest queue snapshot | no growth series |
| `query_msggrid_metrics` | notification | `msggrid.prom` | latest MsgGrid codes | last sample only |
| `query_health_probes` | general | `probes.jsonl` | path/status counts | naive windows crash |
| `query_deployment_events` | general | `events.jsonl` | event preview | naive windows crash |

No tool executes SQL, shell, or remediation. Missing files return `unknown`. Path traversal and ground-truth/eval/document paths are rejected. `data/scenarios/catalog/` is **not** in the forbidden list; `resolve_telemetry_path` can open the evidence catalog. Current tools do not take a path argument.

`query_service_logs` with naive `2026-11-04T14:00:00` raised `ToolError` `tool_failed` / `TypeError`. Direct `in_window` comparison of aware telemetry timestamps to a naive window raised `TypeError: can't compare offset-naive and offset-aware datetimes`. The live planner currently omits windows, so this crash is latent unless a caller passes a console-style naive window.

### Evidence

- Ledger IDs are generated as `EVD-TOOL-NNNN`.
- `original_evidence_ids` is never populated by adapters.
- Catalog IDs such as `EVD-IP-02-MET-001` exist under `data/scenarios/catalog/` and are not copied into tool evidence.
- Source paths are preserved.
- Direct vs derived is labeled for pool sums.
- Interpretations cannot be stored as evidence.
- Console shows source path and full observation in expansions, but the table truncates observations to 160 characters.

Evidence IDs resolve to ledger rows and source files. They do not resolve to catalog `EVD-IP-*` records.

### Reporting

Code-enforced:

- unknown `[K#]` rejected
- unknown `EVD-*` rejected
- confirmed/likely without supporting IDs rejected
- leak markers and a short remediation list rejected

Not code-enforced:

- RCA text must be entailed by cited evidence
- contradictions must appear in the report
- knowledge passages must be considered

Heuristic reports attach the first three citation IDs without using passage content. That can make a report look cited while the RCA ignored the knowledge.

### Evaluation

Recorded investigation baseline (`docs/evaluation/reports/investigation-baseline-v1.md`):

- planner `HeuristicPlanner`
- knowledge `injected_or_unused`
- 9 cases, outcome aligned 2/9, mean tool recall 0.8333, hard fails 0

This audit re-ran `tests/unit/test_investigation_eval.py::test_investigation_eval_suite_heuristic_baseline` as part of the unit suite. That test executes the nine heuristic investigations with unused knowledge. It does not rewrite the baseline files.

RAGAS generation baseline: skipped, `ragas_disabled`. Faithfulness / answer relevancy were not executed.

### Observability

- Phoenix `/healthz` returned 200.
- API startup registered Phoenix project `incidentpilot`.
- LlamaIndexInstrumentor logged that `llama-index-core 0.12.52.post1` is outside `>= 0.14.19`, so LlamaIndex auto-instrumentation did nothing.
- RAG retrieve/assembly emitted local logs with trace IDs during earlier POSTs and during this audit's retrieve probes.
- API logs then failed to export traces: OTLP gRPC to `localhost:6006` received HTTP/1.x 404. Phoenix UI health is not trace ingest.
- No investigation or tool spans exist in `app.observability`.
- Redaction helpers exist for logs/spans.

Phoenix GraphQL/REST trace listing returned `Invalid token`. Trace presence in the Phoenix UI is **NOT VERIFIED**. Export failure **is** verified from API logs.

### Configuration

- Chat model `qwen3:4b`, embed model `embeddinggemma`, RRF and context budgets match ADRs.
- Console talks to `http://127.0.0.1:8000`.
- Running API is bound to `127.0.0.1:8000`. Setup docs still show `--host 0.0.0.0`.
- `.env` was not read or printed.

### Security

See Section 9. No critical leak or unsafe execution was reproduced.

---

## Section 5 — Scenario readiness

Ground-truth files were not opened for this section. Telemetry and the recorded baseline were used. Live API investigations were not re-run.

| Case | Telemetry distinguishability | Live planner / baseline | Readiness |
| --- | --- | --- | --- |
| IP-01-A | Pool overflow 10 on `pay-1`. pg snapshot present. | Baseline `likely`, tool recall 1.0. Overflow rule can fire. | PARTIAL. Outcome aligned in baseline; RCA is overflow-only. |
| IP-01-B | Pool overflow 0. 97 `pay_app` backends. Snapshot `application_name` includes `pay_etl` (37). Tool output keeps `by_usename` only, so ETL is invisible. | Baseline `inconclusive`. | FAIL for mechanism diagnosis. |
| IP-01-C | Pool overflow 8, below the planner threshold. Snapshot has 72 active queries, query text, `query_start`, IO waits. Tool drops those fields. | Baseline `inconclusive`. | FAIL for long-query diagnosis. |
| IP-01-D | Pool overflow 0. Snapshot has 22 `idle in transaction`. Tool **does** return `idle_in_transaction`. Planner ignores it. | Baseline `inconclusive`. | PARTIAL tools, FAIL planner. |
| IP-01-E | Pool overflow 9, below threshold. pg snapshot backend_count 0. Deploy events exist. Last-sample pool metrics hide recycle timing. | Baseline `inconclusive`. | FAIL for recycle diagnosis. |
| IP-02 | Provider snapshot has 1 captured charge with idempotency key. PayOrbis metrics file exists. | Baseline tool recall 0.5. Eval tools used omitted `query_provider_charges`. Planner simulation: `timeout` fills the 4-tool cap with pool/pg/logs/`query_payorbis_metrics`. | FAIL for payment-timeout investigation. |
| IP-03 | Latest `notifications.send`: ready 93800, unacked 60, consumers 3, prefetch 20. DLQ ready 12. Tool returns latest sample, so last ready vs unacked is visible; growth is not. | Baseline `inconclusive`, tool recall 1.0. | PARTIAL. Can see ready vs unacked at last sample; cannot confirm cause. |
| IP-04 | Latest MsgGrid counters: 401=980, 403=562, 429=2415. Logs: 401=490, 403=281, 202=72. Planner can select msggrid + deploy events if description contains 401/credential/msggrid/email. | Baseline `inconclusive`, tool recall 1.0. | PARTIAL. Codes are separable in metrics; RCA still inconclusive. 429 appears in metrics, not in the inspected log status counts. |
| IP-05 | Ready probes split 722/722 between 500 and 200. pg backends 0. Rabbit has one sample. | Baseline `inconclusive` aligned, tool recall 0.0. Eval tools used were pool/payorbis/pg/logs, not health/http. | PARTIAL. Honest inconclusive outcome, wrong diagnostic coverage. |

The system currently prefers inconclusive over a fabricated confirmed cause for most families. That is safer than a false confirmation, and it is not the same as a correct investigation.

---

## Section 6 — Automated test results

| Command / check | Purpose | Result | Persistent state changed? | Verifies intended behavior? |
| --- | --- | --- | --- | --- |
| `ruff check app tests` | Lint | All checks passed | No | Style/lint only |
| `pytest tests/unit -q` | Unit suite | 115 passed, 69 warnings, 2.75s | No DB/index/telemetry writes. Eval unit test reads GT and telemetry. | Yes for unit contracts. Heuristic 9-case run uses unused knowledge. |
| `pytest tests/integration/test_rag_hybrid.py tests/integration/test_rag_phoenix.py` | Live index hybrid + Phoenix health | 8 passed | No | Hybrid tests use dummy embeddings `[0.01]*768`, so they do not verify EmbeddingGemma ranking. Phoenix test only checks `/healthz`. |
| `RUN_INTEGRATION=1 pytest tests/integration/test_dependencies.py` | Postgres `SELECT 1` | 1 passed | No | Connectivity only |
| `python -m app.rag.cli validate-index` | Active index fingerprint | `ok: true` | No | Yes for current fingerprint/count checks |
| `python -m app.rag.cli versions` | List versions | version 1 active | No | Yes |
| Live GET `/health`, `/health/dependencies`, `/v1/scenarios`, `/v1/tools` | API read | 200 | No | Yes for those contracts |
| Live POST unknown/empty/missing/bad service | Validation | 400/400/422/400 | No investigation created | Yes for those errors |
| Live retrieve probes | Real embeddings + active index | 3 queries `ok` | No | Yes for retrieve/assemble, not for investigation use |
| Console browser pass | UI wiring | Overview/form/empty states/theme | No | Yes for those screens. Result rendering after a run: NOT VERIFIED |
| `import app.tools` | Package import | ImportError circular import | No | Reproduced defect |
| `query_service_logs` naive window | Timezone handling | `tool_failed` TypeError | No | Reproduced defect |
| `tests/integration/test_rag_ingest.py` | Ingest | **Not run** | Would truncate RAG tables | Unverified in this audit |
| `tests/integration/test_rag_schema.py` | Schema lifecycle | **Not run** | Mutates lifecycle | Unverified in this audit |
| Live `POST /v1/investigations` real case | End-to-end API investigation | **Not run** | Would be a state-changing app operation | NOT VERIFIED |
| RAGAS | Generation metrics | **Not run** | Would call models | Recorded as skipped |
| Load/stress | Reliability | **Not run** | Forbidden | NOT VERIFIED |

Warnings observed: Pydantic `validate_default`, Starlette TestClient deprecation, LlamaIndex `ServiceManager` deprecation, Phoenix/Pydantic deprecations. None failed tests.

---

## Section 7 — Findings register

| ID | Severity | Component | Location | Reproduced? |
| --- | --- | --- | --- | --- |
| F-01 | High | Workflow / LLM | `workflows/investigation.py` default `HeuristicPlanner`; no Qwen3 call | Inspection + grep |
| F-02 | High | Workflow / RAG | Planner ignores knowledge text; API omits passages | Inspection |
| F-03 | High | Planner / RCA | `HeuristicPlanner._report` overflow ≥ 10 only | Inspection + baseline |
| F-04 | High | Tools | `query_pg_stat_activity` drops query/wait/application_name | Reproduced |
| F-05 | High | RAG | Keyword baseline 0.0; live long query keyword_count 0 | Reproduced + recorded baseline |
| F-06 | High | API / Console | `InvestigationResult` has no citation metadata | Inspection |
| F-07 | High | Planner | `QueuePool` matches token `queue` and selects RabbitMQ | Reproduced |
| F-08 | High | Planner | IP-02 `timeout` fills 4-tool cap and drops `query_provider_charges` | Reproduced + baseline |
| F-09 | High | Observability | OTLP export to `:6006` fails | Reproduced in API logs |
| F-10 | Medium | Tools / API | Naive datetime windows crash log/health/deploy tools | Reproduced |
| F-11 | Medium | Planner | Request time windows never passed to tools | Inspection |
| F-12 | Medium | Tools | Last-sample Prometheus/RabbitMQ summaries hide time patterns | Inspection + tool limits |
| F-13 | Medium | Evidence | Catalog `EVD-IP-*` IDs not preserved | Inspection |
| F-14 | Medium | API | 422 payload differs from `{error,type,code}` | Reproduced |
| F-15 | Medium | API | `retrieve_for_api` swallows all exceptions | Inspection |
| F-16 | Medium | Health | `/health` is liveness-only; model presence unchecked | Inspection + live GET |
| F-17 | Medium | Observability | No investigation/tool spans; LlamaIndex instrumentor inactive | Inspection + startup log |
| F-18 | Medium | Evaluation | Investigation baseline knowledge unused; RAGAS skipped | Recorded reports |
| F-19 | Medium | Reporting | Validator checks IDs, not RCA entailment | Inspection |
| F-20 | Medium | Imports | `import app.tools` circular import | Reproduced |
| F-21 | Medium | Planner | IP-05 eval tool recall 0.0 | Recorded baseline |
| F-22 | Low | Console | Several result fields omitted; observation truncated | Inspection |
| F-23 | Low | Console | Settings imply Qwen3 is used | Reproduced in UI |
| F-24 | Low | Docs | Overview/demo/AGENTS drift | Inspection |
| F-25 | Low | RAG | Embedding digest unused / NULL | Read-only DB |
| F-26 | Informational | Tools | Catalog path is resolvable | Reproduced |
| F-27 | Informational | Deps | Unused LlamaIndex vector-store/LLM packages | Inspection |
| F-28 | Informational | Console | Session-only history | Documented + UI |

### Finding details

**F-01 High — Live investigation does not use Qwen3**  
- File: `backend/app/workflows/investigation.py` `InvestigationWorkflow.__init__`; `backend/app/investigation/planner.py` `HeuristicPlanner`  
- Problem: Approved design says Qwen3 may propose hypotheses and diagnostic checks. Live code never calls the chat model.  
- Evidence: grep found `ollama_chat_model` only in config, console settings, RAGAS config, and an import test.  
- Expected: Qwen3 reasoning behind allowlisted tools.  
- Actual: keyword planner.  
- Impact: investigation quality cannot meet the approved architecture.  
- Fix: add a bounded Qwen3 planner that still cannot execute tools directly.  
- Risk: prompt injection, invalid JSON, latency.  
- Reproduced: inspection.

**F-02 High — Retrieved knowledge is unused and omitted from the API**  
- Files: `planner.py` `_report` uses `knowledge.citations[:3]` only; `schemas/investigation.py` `InvestigationResult`; `console/ui.py` Knowledge Base.  
- Actual: retrieve/assemble can return ready context; investigation result keeps status and citation IDs only.  
- Impact: operators cannot resolve `[K#]`; RCA is not knowledge-grounded.  
- Reproduced: live retrieve succeeded; API schema inspection.

**F-03 High — RCA cannot distinguish IP-01 mechanisms**  
- File: `planner.py` `_report`  
- Actual: only overflow ≥ 10 yields `likely`. IP-01-C overflow is 8; IP-01-E overflow is 9; IP-01-B/D overflow is 0.  
- Baseline: only IP-01-A aligned among IP-01 cases.  
- Impact: family diagnosis fails even when tools collected some signal.  
- Reproduced: telemetry summary + recorded baseline. Live API RCA for these cases: NOT VERIFIED this audit.

**F-04 High — pg_stat tool cannot support long-query or ETL diagnosis**  
- File: `tools/adapters.py` `query_pg_stat_activity`  
- Evidence: IP-01-C snapshot keys include `query`, `query_start`, `wait_event`, `application_name`. Tool output keys are `backend_count`, `by_state`, `by_usename`, `captured_at`, `idle_in_transaction`. IP-01-B `application_name=pay_etl` is dropped.  
- Impact: IP-01-B and IP-01-C cannot be distinguished from tool evidence.  
- Reproduced: yes.

**F-05 High — Keyword retrieval fails on investigation-style queries**  
- Files: `rag/retrieval/search.py` `keyword_search`; recorded `rag-retrieval-baseline-v1.md`  
- Evidence: baseline keyword metrics all 0.0. Live query `Checkout latency and QueuePool timeouts on payment-service.` returned keyword 0, dense 20.  
- Impact: hybrid retrieval degrades to dense-only for realistic incident text.  
- Reproduced: yes.

**F-06 High — Citation resolution is broken at the API/console boundary**  
- Files: `InvestigationResult`, `console/components.py`, `console/ui.py` `render_knowledge`  
- Actual: console states that document title and path are not in the investigation response.  
- Impact: `[K#]` cannot be audited by an operator.  
- Reproduced: inspection + empty Knowledge Base UI. Post-run citation table: NOT VERIFIED.

**F-07 High — `QueuePool` selects the RabbitMQ tool**  
- File: `planner.py` `_calls`, token `"queue"`  
- Evidence: planner simulation for `Checkout latency and QueuePool timeouts on payment-service.` returned pool, pg, logs, **and** `query_rabbitmq_queues`. Baseline IP-01-A/B tools_used include RabbitMQ.  
- Impact: wrong family tools consume the 4-tool budget.  
- Reproduced: yes.

**F-08 High — IP-02 provider charge lookup is dropped**  
- File: `planner.py` `_calls` order and `MAX_TOOLS_PER_ROUND = 4`  
- Evidence: description containing `timeout` and `provider` selected pool, pg, logs, payorbis. Baseline IP-02 tools_used omitted `query_provider_charges`; tool recall 0.5.  
- Impact: unknown payment outcome / idempotency evidence is not collected.  
- Reproduced: planner simulation + baseline.

**F-09 High — Phoenix health is not trace delivery**  
- Files: `core/config.py` `phoenix_endpoint=http://localhost:6006`; `observability/phoenix.py`  
- Evidence: API log `Failed to export traces to localhost:6006` ... `HTTP status 404`. `/health/dependencies` still `phoenix: ok`.  
- Impact: operators cannot use Phoenix to audit investigations.  
- Reproduced: yes.

**F-10 Medium — Naive time windows crash windowed tools**  
- Files: `tools/parsers.py` `in_window`; `console/ui.py` datetime-local; `schemas/investigation.py` accepts naive datetimes  
- Reproduced: yes, local tool call. Live console investigation with a window: NOT VERIFIED. Currently latent because the planner omits windows.

**F-11 Medium — Time windows are collected and then ignored**  
- Files: `context.py` stores windows; `planner.py` `_calls` does not pass them  
- Impact: IP-05 clock-skew / window filtering cannot work on the live path.  
- Reproduced: inspection.

**F-12 Medium — Last-sample metrics hide recycle and queue growth**  
- Files: `parsers.latest_prom_by_identity`; `query_rabbitmq_queues` limitation `latest_sample_only`  
- Impact: IP-01-E synchronized recycle and IP-03 growth are weakly observable.  
- Reproduced: inspection + IP-03 tool call.

**F-13 Medium — Original catalog evidence IDs are not preserved**  
- Files: `evidence.py`; adapters never pass `original_evidence_ids`  
- Impact: ledger IDs do not map to `EVD-IP-*` catalog records. Source paths still exist.  
- Reproduced: inspection.

**F-14 Medium — 422 contract mismatch**  
- Files: `core/errors.py`; live POST missing description  
- Reproduced: yes.

**F-15 Medium — RAG failures are swallowed without error class**  
- File: `api/investigation_service.py` `retrieve_for_api`  
- Impact: operators see `retrieval_failed` without cause. Investigation can continue on tools.  
- Reproduced: inspection.

**F-16 Medium — Health checks overstate readiness**  
- File: `api/health.py`  
- `/health` never checks Postgres/Ollama/Phoenix. Dependency check does not verify model names.  
- Reproduced: live GET + inspection.

**F-17 Medium — Investigation tracing is missing**  
- Files: `observability/tracing.py`; startup log instrumentor warning  
- Reproduced: inspection + logs.

**F-18 Medium — Evaluation does not measure live RAG-grounded investigation**  
- Files: `evaluation/investigation.py`; recorded reports  
- Baseline knowledge `injected_or_unused`. RAGAS skipped.  
- Reproduced: recorded reports + unit eval test.

**F-19 Medium — Report validation is structural**  
- File: `investigation/report.py`  
- A `likely` report can cite real evidence IDs while the RCA sentence ignores contradictory observations.  
- Reproduced: inspection.

**F-20 Medium — `app.tools` package import fails**  
- Files: `tools/__init__.py`, `investigation/__init__.py`, `tools/execute.py`  
- Live API works because `app.main` imports investigation first. `python -c "import app.tools"` fails.  
- Reproduced: yes.

**F-21 Medium — IP-05 baseline used the wrong tools**  
- Recorded baseline tools_used vs expected health/http. Outcome still inconclusive.  
- Reproduced: recorded report. Live IP-05 POST: NOT VERIFIED.

**F-22 to F-25 Low** — omitted UI fields, misleading settings label, stale docs, unused embedding digest.

**F-26 Informational** — catalog files are readable through `resolve_telemetry_path`. Current tools do not accept paths.

**F-27 Informational** — unused LlamaIndex integration packages remain declared.

**F-28 Informational** — session history is intentionally ephemeral.

No Critical finding was confirmed. Ground-truth leakage, unsafe tool execution, and fabricated telemetry were not observed.

---

## Section 8 — Missing functionality

### Defects (implemented surface that does not meet the approved behavior)

- Qwen3 investigation reasoning
- Knowledge-grounded planning and citation resolution in the console
- IP-01 mechanism distinction
- Keyword retrieval quality
- Time-window propagation and timezone-safe filtering
- Phoenix trace export
- Investigation/tool tracing
- RAGAS execution

### Intentionally deferred or documented limitations

- Persistent investigation history
- Evaluation scores in the API/console
- Document browser
- Production remediation
- Multi-agent orchestration
- Quality pass/fail gates on first baselines
- Next.js frontend

### Unverified rather than missing

- Live console rendering of a completed investigation
- Failed index activation retaining the previous snapshot, in this environment, during this audit
- Concurrent investigations
- Ollama chat failure handling

---

## Section 9 — Security and safety assessment

| Area | Assessment |
| --- | --- |
| Secrets | `.env` was not read. Logs/spans have redaction helpers. This report contains no credentials. |
| Ground-truth isolation | Ingest registry and tool path guards reject `data/scenarios/ground_truth`. Unit tests cover this. Evaluator loads GT offline. |
| Prompt injection | Retrieved text is marked untrusted in assembled context. Live planner does not feed that text to a model. Residual risk rises if Qwen3 is added without the same boundary. |
| Arbitrary tool execution | Allowlist, `extra=forbid`, forbidden keys `sql`/`command`/`shell`/`path`. No shell/SQL tools. |
| Evidence fabrication | Missing files become `unknown`. Interpretations cannot be stored as evidence. |
| Data access | Tools read local synthetic files only. ShopSphere service databases are not queried. |
| Read-only boundary | All 10 registered tools are `read_only: true`. Report validator blocks a short remediation list. |
| Trace/log exposure | RAG logs store fingerprints and short previews. Full chunk text is not logged. Phoenix export currently fails, so trace contents in Phoenix were not inspected. |
| Catalog exposure | Evidence catalog is not GT, but it is readable by the path resolver. Tools do not currently request it. |

Safety posture for lab use is acceptable. Investigation answers should still be treated as untrusted until planner, tools, and citation resolution are fixed.

---

## Section 10 — Reliability and performance

Load tests were not run.

| Topic | Observation |
| --- | --- |
| Timeouts | Workflow 180s; console investigation client 180s; embed HTTP 120s; health checks 3s; overview client 8s. No per-tool timeout. |
| Retries | Embedding retries 3 times with backoff. Investigation tools are not retried. Phoenix export retries then fails. |
| DB connections | Async engine for health; sync engine for RAG. `pool_pre_ping=True`. Pool size defaults were not load-tested. |
| Ollama | Embed succeeded. Chat unused. Dependency check is reachability only. |
| Long investigations | Heuristic path is short. A future Qwen3 path could approach the 180s timeout. |
| Concurrency | Each request builds a new Workflow with `num_workers=1`. Concurrent retrieve vs activation not tested. Sync retrieve on the API path is offloaded with `asyncio.to_thread`; tool execution is not. |
| Memory | Tools load whole telemetry files. IP-05 health has 2888 probe rows; IP-03 RabbitMQ has 561 samples. Acceptable for lab files; unbounded growth is untested. |
| Error recovery | RAG failure falls back to tools. Tool failure becomes a limitation. Unexpected exceptions become 500 `investigation failed`. Naive window TypeError is caught as `tool_failed`. |
| Process model | One API process and one console process were already running and were left running. |

---

## Section 11 — Manual testing readiness

Manual testing of wiring can begin. Manual testing of investigation quality should wait for P0/P1 fixes if the goal is a credible demo.

### Prerequisites already true

- API, console, Postgres, Ollama, Phoenix UI process are up
- Active RAG index validates
- 9 scenarios and 10 tools are listed
- Console navigation and empty states work

### What must be manually tested after approval

1. One approved `POST /v1/investigations` / console run for IP-01-A, without a time window.
2. The same run with a `datetime-local` window, to see whether the live path crashes or ignores the window.
3. Console result rendering: evidence expansions, citation IDs, limitations, omitted fields.
4. IP-01-B/C/D/E descriptions that do not contain `QueuePool`, to observe RCA text.
5. IP-02 description with and without the word `timeout`.
6. IP-03 description containing `queue` vs `QueuePool`.
7. IP-04 description containing `401` vs `429`.
8. IP-05 description containing `conflicting` vs a generic checkout failure.
9. Phoenix UI after a retrieve, to confirm whether any spans arrived despite export errors.

### What cannot currently be tested

- Qwen3 investigation behavior
- RAGAS faithfulness
- Ingest/activation rollback, without a permitted ingest
- Trace-based investigation debugging in Phoenix
- Citation-to-document resolution in the console

Do not paste ground truth into the console. Do not use diagnostic tools for remediation.

---

## Section 12 — Recommended remediation roadmap

No fixes were implemented.

### P0 — Must fix before meaningful manual testing of investigations

- Stop treating `QueuePool` as a RabbitMQ keyword.
- Pass request time windows into tools, and normalize naive vs aware timestamps.
- Return citation metadata, or a citation-resolution payload, with the investigation result.
- Make `query_pg_stat_activity` expose the snapshot fields needed for IP-01-B/C/D without executing SQL.

### P1 — Must fix before a controlled demonstration

- Replace or supplement `HeuristicPlanner` with bounded Qwen3 planning that still cannot execute tools.
- Use retrieved knowledge in planning/RCA, and show passages in the console.
- Raise the 4-tool cap or rank tools so IP-02 keeps `query_provider_charges`.
- Make RCA consider idle-in-transaction, backend/application_name, query duration, and deploy/recycle signals.
- Point OTLP at the Phoenix collector port, not the UI port.
- Align 422 errors with the application error contract.
- Repair `app.tools` circular import.

### P2 — Important improvements

- Keyword query rewriting or `websearch_to_tsquery` so hybrid retrieval is actually hybrid.
- Preserve catalog evidence IDs in `original_evidence_ids` if that is the approved provenance model.
- Add investigation and tool spans.
- Check required Ollama models in `/health/dependencies`.
- Record embedding model digest in the fingerprint.
- Expand report validation beyond ID existence.
- Add tests for naive windows, QueuePool routing, 422 bodies, and live EmbeddingGemma ranking.
- Update stale architecture/demo/AGENTS docs.

### P3 — Future enhancements

- Persist investigation history.
- Serve evaluation reports through the API.
- Optional RAGAS runs.
- Multi-sample metric/queue trends.
- Citation document browser.

---

## Section 13 — Final verdict

| Question | Verdict | Why |
| --- | --- | --- |
| Does the application start correctly? | PASS | API `:8000` and console `:8080` were already running and responded. |
| Does the API function correctly? | PARTIAL | Read endpoints and validation work. Investigation success body not re-verified. Result contract omits knowledge. 422 shape differs. |
| Does the console function correctly? | PARTIAL | Navigation, form, empty states, theme, and health display work. Result/citation rendering after a run was not re-verified. Several backend fields are discarded by design of the current renderer. |
| Does an investigation complete successfully? | PARTIAL | Unit heuristic suite completed 9 cases. Current API logs show earlier POST 200s. This audit did not submit a live investigation. |
| Does RAG retrieve useful knowledge? | PARTIAL | Dense retrieve and context assembly work on the active index. Keyword branch fails on realistic queries. Investigation does not use the passages. |
| Are diagnostic tools reliable? | PARTIAL | Tools read real files and stay read-only. Summaries drop distinguishing fields. Naive windows crash. |
| Is evidence traceable? | PARTIAL | `EVD-TOOL-*` IDs and source paths exist. Catalog IDs and timestamps are weakly surfaced. Console citation trace stops at `[K#]`. |
| Are conclusions grounded? | FAIL | Live RCA is a heuristic overflow rule. Knowledge is unused. Baseline aligned 2/9. |
| Does the system handle inconclusive cases? | PARTIAL | IP-05 baseline stayed inconclusive with no hard fail. Tool coverage for that case was 0.0. |
| Is observability working? | FAIL | Phoenix UI health passes. Trace export fails. Investigation spans are absent. |
| Is the system ready for manual testing? | PARTIAL | Safe lab UI/API inspection can start. Quality/demo testing should wait. |

**Overall: PARTIAL.** The lab stack is up. The complete investigation product is not yet a grounded, family-aware, observable system.

---

## Appendix — Commands executed in this audit

```text
ruff check app tests
pytest tests/unit -q
pytest tests/integration/test_rag_hybrid.py tests/integration/test_rag_phoenix.py -q
RUN_INTEGRATION=1 pytest tests/integration/test_dependencies.py -q
python -m app.rag.cli validate-index
python -m app.rag.cli versions
GET  /health
GET  /health/dependencies
GET  /v1/scenarios
GET  /v1/tools
POST /v1/investigations   # validation-only payloads: unknown scenario, empty description, missing description, bad service
retrieve() probes against the active index
read-only SQL counts against rag_* tables
local tool calls for pg_stat, rabbitmq, naive windows
console browser inspection without submitting an investigation
```

Not executed: ingest, reindex, migrations, telemetry generation, ground-truth regeneration, live scenario investigations, RAGAS, load tests, service restarts.
