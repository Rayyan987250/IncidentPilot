# IncidentPilot remediation report

- Date: 2026-12-25
- Scope: remediate findings F-01 through F-28 from `docs/audits/incidentpilot-full-system-audit.md`
- Original audit verdict: **PARTIAL**
- This report does not overwrite the original audit, the remediation baseline, or the recorded pre-fix evaluation baselines.

Inspection is not treated as a successful test. Live results below were captured from the running lab after the final planner changes.

---

## A. Executive summary

The original audit found a lab system that started, served a console, and ran read-only tools, but the live investigation path used `HeuristicPlanner`, ignored retrieved knowledge, lost diagnostic fields, failed keyword retrieval, and did not export traces.

Remediation kept the approved stack: FastAPI, one LlamaIndex Workflow, PostgreSQL + pgvector, host Ollama (`qwen3:4b`, `embeddinggemma`), NiceGUI, Phoenix. No Redis, Qdrant, LangGraph, or extra services were added.

What now works, with evidence:

- Live `POST /v1/investigations` uses `planner_mode=qwen3`.
- Retrieved `[K#]` passages reach planning and the API/console with resolvable titles and paths.
- Diagnostic tools stay allowlisted and read-only. Application code validates names, arguments, windows, duplicates, and the four-tool cap.
- IP-01-A live RCA distinguishes application pool overflow from PostgreSQL server exhaustion.
- IP-05 live outcome remains `inconclusive`.
- Keyword retrieval is no longer 0.0. Hybrid RRF P@5 is 0.425.
- Phoenix accepted a real investigation trace with parent-child spans under `investigation.run`.
- Ruff passed. Unit tests: **158 passed**. Safe integration tests: **9 passed**.

What remains incomplete:

- IP-03 live outcome is `inconclusive` while the isolated evaluator expected a confirmed family cause.
- Live `pass_if` phrase hits were empty on all nine cases.
- Hypothesis states often stay `proposed` or `unresolved` after evidence is collected.
- Report validation is still mostly structural (F-19).
- RAGAS was not run.
- Active index embedding digest is still NULL; recording is implemented for a future ingest, and the index was not rebuilt.
- Unused declared packages (`langchain-community`, `graphql-core`) were left in place.

Readiness:

| Question | Assessment |
| --- | --- |
| Manual testing of UI/API wiring | Yes |
| Controlled demonstration of investigation quality | Yes, with the remaining RCA and hypothesis limitations disclosed |
| Portfolio demonstration | Yes, as a lab system, not as production RCA |
| Production deployment | No |

---

## B. Finding-by-finding results

### F-01 High — Live investigation did not use Qwen3

- Original problem: live planner was `HeuristicPlanner`.
- Root cause: workflow defaulted to the heuristic planner; no Ollama chat call existed on the live path.
- Files changed: `backend/app/investigation/qwen.py`, `llm.py`, `backend/app/prompts/investigation.py`, `backend/app/workflows/investigation.py`
- Fix: live default is `QwenPlanner`. Qwen3 proposes structured JSON. Application code validates and executes tools. Invalid or unavailable model output falls back to a labeled heuristic (`planner_fallback_heuristic`).
- Tests: `tests/unit/test_qwen_planner.py`
- Test results: unit tests passed. Live nine-case eval and live API IP-01-A / IP-05 returned `planner_mode=qwen3`.
- Final status: **FIXED**

### F-02 High — Retrieved knowledge unused and omitted

- Original problem: planner ignored passage text; API kept only status and a few citation IDs.
- Root cause: knowledge was assembled, then dropped before planning and from `InvestigationResult`.
- Files changed: `qwen.py`, `workflows/investigation.py`, `schemas/investigation.py`, console renderers
- Fix: planner prompt includes labeled `[K#]` passages and states that knowledge is not incident proof. API returns the knowledge payload.
- Tests: `test_qwen_planner.py`, `test_rag_failure_and_citations.py`, `test_investigation_workflow.py`
- Test results: unit tests passed. Live IP-01-A knowledge status `ready`; citations K1–K3 resolved.
- Final status: **FIXED**

### F-03 High — RCA could not distinguish IP-01 mechanisms

- Original problem: overflow ≥ 10 was the only likely RCA.
- Root cause: heuristic report used one threshold.
- Files changed: `backend/app/investigation/rca.py`
- Fix: evidence-based assessment considers pool overflow/pending/timeouts, backend counts, idle-in-transaction, ETL sessions, long queries, recycle config, provider charges, queue growth, and MsgGrid 401s. Application overflow is not reported as server exhaustion.
- Tests: investigation workflow/eval tests; live IP-01-A
- Test results: live IP-01-A RCA: “Application pool telemetry shows overflow… PostgreSQL backend_count=52 does not by itself show server connection exhaustion.” IP-03 still returns inconclusive.
- Final status: **PARTIALLY FIXED**

### F-04 High — pg_stat tool dropped diagnostic fields

- Original problem: query, wait, application name, and timings were discarded.
- Root cause: adapter summarized counts only.
- Files changed: `backend/app/tools/adapters.py`, parsers, evidence contracts
- Fix: preserve PID, database, user, application name, state, wait event, timestamps, duration, and redacted/capped query text.
- Tests: `tests/unit/test_evidence_contracts.py`, `test_investigation_tools.py`
- Test results: unit tests passed. Live IP-01-A pg_stat observation included `backend_count`, `by_application_name`, `by_wait_event`, `idle_in_transaction`, `long_running_queries`.
- Final status: **FIXED**

### F-05 High — Keyword retrieval failed on investigation queries

- Original problem: keyword baseline metrics were 0.0; `plainto_tsquery` ANDed terms.
- Root cause: long technical queries required every token.
- Files changed: `backend/app/rag/retrieval/keyword.py`, `search.py`
- Fix: sanitized OR `to_tsquery('simple', ...)`. PostgreSQL FTS was kept.
- Tests: `tests/unit/test_imports_and_keyword.py`; live retrieval eval
- Test results: live probes for `QueuePool`, `idle in transaction`, `pg_stat_activity`, `PayOrbis`, and mixed incident text returned keyword hits. Keyword P@5 0.3 / R@10 0.7396 / MRR 0.5889 / nDCG 0.5497.
- Final status: **FIXED**

### F-06 High — Citation metadata missing

- Original problem: console could not resolve `[K#]` to documents.
- Root cause: investigation response omitted citation objects.
- Files changed: investigation schema, workflow result, console knowledge rendering
- Fix: API returns citation ID, title, type, path, excerpt, and index metadata. Unresolved IDs are not fabricated.
- Tests: `test_rag_failure_and_citations.py`, console formatter tests
- Test results: live API returned K1–K3 with titles and paths. Console Knowledge Base displayed the same fields.
- Final status: **FIXED**

### F-07 High — QueuePool selected RabbitMQ

- Original problem: token `queue` matched `QueuePool`.
- Root cause: substring routing.
- Files changed: `backend/app/investigation/routing.py`
- Fix: pool/PostgreSQL/Rabbit families use explicit phrases and tokens. QueuePool does not select RabbitMQ.
- Tests: `tests/unit/test_routing_and_windows.py`
- Test results: QueuePool, PostgreSQL pool, RabbitMQ pool/queue, mixed terms, and application pool cases passed. Live IP-01-A tools were pool, pg_stat, and logs; RabbitMQ was not selected.
- Final status: **FIXED**

### F-08 High — IP-02 dropped provider-charge lookup

- Original problem: four-tool cap filled with weaker matches.
- Root cause: keyword order, not investigation value.
- Files changed: `routing.py`, Qwen coverage merge
- Fix: provider-charge and PayOrbis tools rank first for provider incidents. Cap remains 4 per round.
- Tests: routing tests; live IP-02 eval
- Test results: live IP-02 tools included `query_provider_charges` and `query_payorbis_metrics`. Tool recall 1.0.
- Final status: **FIXED**

### F-09 High — Phoenix OTLP export failed

- Original problem: export to `:6006` failed; UI health was treated as delivery.
- Root cause: wrong protocol/path and Phoenix 23 auth on the lab container.
- Files changed: `backend/app/observability/phoenix.py`, `docker-compose.yml`
- Fix: OTLP HTTP `/v1/traces`. Lab compose sets `PHOENIX_ENABLE_AUTH=false`.
- Tests: live span query after a real investigation
- Test results: Phoenix project `incidentpilot` stored `investigation.run` and child spans.
- Final status: **FIXED**

### F-10 Medium — Naive time windows crashed tools

- Original problem: naive vs aware datetime comparison.
- Root cause: tools compared request timestamps to aware telemetry without normalization.
- Files changed: `backend/app/investigation/timewindow.py`, parsers, context
- Fix: convert to timezone-aware UTC. Naive values are assumed UTC and recorded as `naive_timestamp_assumed_utc`. Invalid ranges raise `invalid_time_window`.
- Tests: `test_routing_and_windows.py`
- Test results: UTC, offsets, naive, start-after-end, and boundary cases passed.
- Final status: **FIXED**

### F-11 Medium — Time windows collected then ignored

- Original problem: planner never passed windows to tools.
- Root cause: tool calls omitted window arguments.
- Files changed: routing, Qwen planner, heuristic planner, workflow normalization
- Fix: validated UTC windows are copied onto applicable tool calls.
- Tests: heuristic planner window test; live IP-01-A request windows `2026-11-04T14:02:00Z`–`14:47:00Z`
- Test results: unit tests passed. Live tools returned windowed sample counts.
- Final status: **FIXED**

### F-12 Medium — Last-sample metrics hid time patterns

- Original problem: Prometheus/Rabbit summaries kept only the last sample.
- Root cause: `latest_sample_only` aggregation.
- Files changed: adapters, parsers
- Fix: windowed first/last/min/max and growth/recycle signals where the metric supports them.
- Tests: investigation tool tests
- Test results: unit tests passed. Live pool observations included `overflow_max`, `pending_max`, and series/sample counts.
- Final status: **FIXED**

### F-13 Medium — Original catalog evidence IDs not preserved

- Original problem: `EVD-IP-*` IDs never reached the ledger.
- Root cause: adapters did not attach catalog IDs. Report citations correctly stay `EVD-TOOL-*`.
- Files changed: `backend/app/tools/catalog.py`, adapters, evidence records
- Fix: matching catalog IDs are stored in `original_evidence_ids`. Fake IDs are not generated.
- Tests: `test_evidence_contracts.py`
- Test results: unit tests passed. Live IP-01-A original IDs included `EVD-IP-01-A-MET-001` and `EVD-IP-01-A-PG-001`. Live IP-05 included `EVD-IP-05-HLT-001`.
- Final status: **FIXED**

### F-14 Medium — 422 contract mismatch

- Original problem: validation errors did not match `{error,type,code}`.
- Root cause: no `RequestValidationError` handler.
- Files changed: `backend/app/core/errors.py`
- Fix: stable payload with `error`, `type`, `code`, and `details`.
- Tests: `tests/unit/test_api_contracts.py`
- Test results: live POST missing `description` returned HTTP 422 `invalid_request`.
- Final status: **FIXED**

### F-15 Medium — RAG exceptions swallowed

- Original problem: retrieval failures lost the error category.
- Root cause: broad exception handling without a safe code.
- Files changed: `investigation_service.py`, workflow retrieve path
- Fix: `retrieval_failed` stays distinct from insufficient context. Safe error codes are logged. Investigations may continue on telemetry.
- Tests: `test_rag_failure_and_citations.py`
- Test results: unit tests passed.
- Final status: **FIXED**

### F-16 Medium — Health checks overstated readiness

- Original problem: `/health` was liveness-only; models were unchecked.
- Root cause: dependency probe did not verify pgvector, index, or model names.
- Files changed: `backend/app/api/health.py`
- Fix: `/health` remains liveness. `/health/ready` checks Postgres, pgvector, active index, Ollama, Qwen3, and EmbeddingGemma. Phoenix is optional.
- Tests: `test_api_contracts.py`, `test_health.py`
- Test results: live `/health/ready` returned `ready` with all required checks `ok`.
- Final status: **FIXED**

### F-17 Medium — Investigation tracing missing

- Original problem: no investigation or tool spans.
- Root cause: only RAG spans existed; thread offload dropped context.
- Files changed: `workflows/investigation.py`, `observability/tracing.py`
- Fix: spans for run, intake, retrieve, plan, tool, and report. Context is copied into worker threads.
- Tests: RAG observability unit tests; live Phoenix query
- Test results: latest live IP-05 trace `60a6feab653228d405eab2734881686e` had `investigation.run` as root and parented intake, RAG, plan, tool, and report spans.
- Final status: **FIXED**

### F-18 Medium — Evaluation did not measure live RAG-grounded investigation

- Original problem: baseline used unused knowledge and the heuristic planner. RAGAS skipped.
- Root cause: evaluator defaulted to offline heuristic scoring only.
- Files changed: `evaluation/investigation.py`, `rag/cli.py`
- Fix: `--live` scores Qwen3 with retrieved knowledge. Citation resolution and original IDs are recorded. RAGAS remains optional and is reported as skipped when not run.
- Tests: `test_investigation_eval.py`
- Test results: live eval executed all nine cases. RAGAS status `skipped` / `ragas_disabled`.
- Final status: **PARTIALLY FIXED**

### F-19 Medium — Report validation is structural

- Original problem: a likely report could cite real IDs while ignoring contradictory observations.
- Root cause: validator checks IDs, leak markers, and remediation phrases, not RCA entailment.
- Files changed: `investigation/report.py` (existing structural checks retained)
- Fix: confirmed/likely still requires supporting evidence IDs. Full entailment checking was not added.
- Tests: `test_report_validation.py`
- Test results: structural tests passed.
- Final status: **PARTIALLY FIXED**

### F-20 Medium — `import app.tools` circular import

- Original problem: package import failed.
- Root cause: eager imports across tools and investigation packages.
- Files changed: `backend/app/tools/__init__.py`, investigation package init
- Fix: lazy exports. Submodules import independently.
- Tests: `test_imports_and_keyword.py`
- Test results: `import app.tools` succeeded in unit tests. API startup succeeded.
- Final status: **FIXED**

### F-21 Medium — IP-05 tool recall was zero

- Original problem: required health/HTTP diagnostics were not selected.
- Root cause: routing and live planner missed conflict coverage.
- Files changed: `routing.py`, Qwen coverage merge
- Fix: conflict/incomplete language selects health and HTTP tools. IP-05 is not given a hardcoded cause.
- Tests: `test_ip05_selects_health_and_http_without_confirming`, `test_qwen_coverage_keeps_ip05_health_and_http_tools`
- Test results: live IP-05 selected `query_health_probes` and `query_http_metrics`, tool recall 1.0, outcome `inconclusive`.
- Final status: **FIXED**

### F-22 Low — Console omitted important fields

- Original problem: hypotheses, citations, limitations, and evidence details were incomplete.
- Root cause: result renderer showed a subset of the payload.
- Files changed: `backend/app/console/components.py`, `ui.py`
- Fix: console shows outcome, planner mode, RCA, hypotheses, evidence, original IDs, citations, and limitations.
- Tests: console formatter tests; browser run of IP-01-A
- Test results: browser displayed `likely`, `ready`, `Planner: qwen3 · qwen3`, RCA, hypotheses, evidence rows, and resolved Knowledge Base citations.
- Final status: **FIXED**

### F-23 Low — Misleading settings label

- Original problem: settings implied Qwen3 usage incorrectly.
- Root cause: label did not match live planner behavior.
- Files changed: `backend/app/console/ui.py`
- Fix: “Live planner uses this model when Ollama is reachable.”
- Tests: browser Settings page
- Test results: label rendered as above, with `qwen3:4b`.
- Final status: **FIXED**

### F-24 Low — Stale documentation

- Original problem: overview, demo, and agent docs described Phase 0 or heuristic planning.
- Root cause: docs were not updated after later phases and this remediation.
- Files changed: `README.md`, `AGENTS.md`, `docs/architecture/overview.md`, `docs/architecture/decisions.md`, `docs/setup/environment.md`, `docs/demo-scenarios/README.md`, `docs/evaluation/plan.md`, `frontend/README.md`
- Fix: docs now describe the verified workflow, endpoints, Qwen3 planner, keyword retrieval, and session-only history.
- Tests: n/a
- Test results: documentation updated after live verification.
- Final status: **FIXED**

### F-25 Low — Unused embedding digest

- Original problem: active index digest was NULL.
- Root cause: ingest never recorded the Ollama digest.
- Files changed: embeddings, pipeline, validate-index CLI
- Fix: future ingests record and validate the digest. The active snapshot was not rebuilt, so digest remains NULL. Fingerprint still matches.
- Tests: embedding/lifecycle unit tests; `validate-index`
- Test results: `ok: true`, `digest_recorded: false`, fingerprint match.
- Final status: **PARTIALLY FIXED**

### F-26 Informational — Catalog path resolution

- Original problem: catalog files were readable through the telemetry resolver.
- Root cause: catalog lived under `data/scenarios/` and tools needed IDs without opening ground truth.
- Files changed: `store.py`, `catalog.py`
- Fix: path traversal and ground-truth/eval/document paths stay blocked. Catalog IDs are read through the catalog helper.
- Tests: ground-truth path tests
- Test results: ground-truth ingest and tool reads are rejected.
- Final status: **FIXED**

### F-27 Informational — Unused dependencies

- Original problem: unused LlamaIndex/LangChain packages remained declared.
- Root cause: earlier scaffolding.
- Files changed: none removed
- Fix: `llama-index-llms-ollama` is required by Qwen3. `llama-index-vector-stores-postgres` is imported by `tests/unit/test_imports.py`. `langchain-community` and `graphql-core` were not removed because they were not proven unused by every transitive test/eval path.
- Tests: import tests
- Test results: imports passed.
- Final status: **NOT FIXED**

### F-28 Informational — Session-only investigation history

- Original problem: console history disappears on refresh.
- Root cause: approved architecture has no investigation persistence.
- Files changed: console copy and docs
- Fix: documented as a current limitation. Persistent history was not added.
- Tests: console session tests
- Test results: Investigations page states that history is session-only.
- Final status: **FIXED** (limitation documented; persistence not implemented)

---

## C. Architecture integrity

The approved architecture was preserved:

- Modular monolith, Python 3.11, FastAPI, Pydantic, one LlamaIndex Workflow
- PostgreSQL 16 + pgvector, SQLAlchemy 2.x, Alembic
- NiceGUI console
- Host Ollama with Qwen3 and EmbeddingGemma
- Phoenix + OpenTelemetry
- Pytest and Ruff
- Docker Compose for PostgreSQL and Phoenix only

No Redis, Celery, Kafka, Qdrant, Elasticsearch, LangGraph, swarm, or PgBouncer was introduced.

Deviations and lab choices:

- Phoenix 23 lab compose disables auth so unauthenticated OTLP can land. This is a lab setting, not a production auth design.
- A labeled heuristic fallback remains if Qwen3 fails. Live verification after the prompt and coverage fixes used Qwen3 on all nine eval cases.
- Application routing still fills diagnostic coverage when Qwen3 omits high-value allowlisted tools. The model still cannot execute tools.

Knowledge `[K#]` and telemetry `EVD-*` remain separate. Ground truth stayed in the evaluator. The RAG index was not rebuilt. Telemetry and scenario definitions were not changed.

---

## D. RAG verification

| Item | Value |
| --- | --- |
| Document count | 39 |
| Chunk count | 138 |
| Active index version | 1 (`d94189c1-6369-45eb-925f-32187d825053`) |
| Embedding model | `embeddinggemma`, 768, cosine |
| Digest | NULL on the active snapshot |
| Fingerprint | match |

Retrieval metrics from the live active index (`rag-eval-v1`, 8 queries):

| Stage | P@5 | R@10 | MRR | nDCG@10 |
| --- | --- | --- | --- | --- |
| Dense | 0.35 | 0.9375 | 0.8438 | 0.7932 |
| Keyword | 0.30 | 0.7396 | 0.5889 | 0.5497 |
| RRF / hybrid | 0.425 | 0.8229 | 0.8542 | 0.7503 |

Citation resolution: live investigations returned K1–K3 with titles, types, and `data/documents/...` paths. The console Knowledge Base rendered those citations and excerpts.

Remaining retrieval limitations:

- Keyword ranking is useful but weaker than dense/hybrid.
- `max_connections` fused to an order-service architecture document in one probe.
- Context assembly still uses the approved 3000/4000 token budget and NoOp reranker.
- The original `rag-retrieval-baseline-v1` files were left unchanged. Current metrics are in `docs/evaluation/reports/rag-retrieval-remediation-v1.*`.

---

## E. Investigation workflow verification

Runtime flow:

1. API validates `IncidentRequest`.
2. Workflow intake normalizes the time window to UTC.
3. RAG retrieve + context assembly produce labeled `[K#]` passages, or `retrieval_failed`.
4. Qwen3 receives incident text, window, knowledge, evidence, hypotheses, and tool descriptions.
5. Application code sanitizes arguments, drops unknown tools, merges routing coverage, enforces the four-tool cap, and skips duplicates.
6. Allowlisted read-only tools execute and write `EVD-TOOL-*` records with original catalog IDs.
7. After bounded rounds, an evidence report is built or a Qwen draft is validated.
8. The API returns planner mode, knowledge, hypotheses, evidence, citations, limitations, and the report.

Qwen3 was genuinely used: live API IP-01-A and IP-05 returned `planner_id=qwen3` and `planner_mode=qwen3`. The console showed the same planner labels.

Tool boundary: Qwen3 never received SQL or shell execution. Forbidden argument keys are rejected. Unknown tools are dropped.

Knowledge vs telemetry: planner instructions say passages are not incident proof. Reports cite `[K#]` separately from `EVD-TOOL-*`. Live IP-01-A RCA cited pool overflow and backend_count from telemetry, and distinguished that from server exhaustion.

---

## F. Scenario evaluation

Live Qwen3 + retrieved knowledge, scored only in the evaluator. Ground truth was not passed to the workflow.

| Scenario | Tools | Evidence coverage | Hypotheses | Outcome | GT comparison | Pass/fail | Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- |
| IP-01-A | pool, pg_stat, logs | original IDs present | proposed, proposed | likely | aligned with confirmed family | Pass | pass_if phrases not hit |
| IP-01-B | pool, pg_stat, logs | original IDs present | unresolved x4 | likely | aligned | Pass | hypotheses not updated to supported |
| IP-01-C | pool, PayOrbis, pg_stat | original IDs present | proposed x4 | likely | aligned | Pass | pass_if phrases not hit |
| IP-01-D | pool, PayOrbis, pg_stat, charges, logs | charges unknown | unresolved | likely | aligned | Pass | missing charge telemetry disclosed |
| IP-01-E | deploy, pool, PayOrbis, pg_stat | original IDs present | proposed | likely | aligned | Pass | pass_if phrases not hit |
| IP-02 | HTTP, PayOrbis, charges | original IDs present | supported, supported, unresolved | likely | aligned | Pass | pass_if phrases not hit |
| IP-03 | deploy, MsgGrid, RabbitMQ | MsgGrid unknown | proposed | inconclusive | expected confirmed family | Fail | RCA stays inconclusive |
| IP-04 | deploy, HTTP, MsgGrid, logs | original IDs present | supported, unresolved | likely | aligned | Pass | pass_if phrases not hit |
| IP-05 | health, HTTP, pool, PayOrbis, pg_stat, charges, logs | health/HTTP present; charges unknown | unresolved x3 | inconclusive | must stay inconclusive | Pass | conflicting/missing telemetry disclosed |

Aggregate live: 9 cases, 8 outcome-aligned, mean tool recall 1.0, hard fails 0, all `planner_mode=qwen3`, all knowledge `ready`, all citations resolved.

Heuristic regression suite after remediation: 8/9 aligned, mean tool recall 1.0, IP-05 inconclusive, IP-03 inconclusive.

---

## G. Testing results

| Check | Result |
| --- | --- |
| Ruff `app tests` | All checks passed |
| Unit tests | 158 passed, 71 warnings |
| Safe integration | 9 passed (`test_rag_hybrid`, `test_rag_phoenix`, `test_dependencies` with `RUN_INTEGRATION=1`) |
| Unsafe integration | `test_rag_ingest.py` and `test_rag_schema.py` were not run because they truncate RAG tables |
| API contracts | unit tests passed; live 422 and `/health/ready` verified |
| Workflow | unit tests passed; live Qwen3 investigations completed |
| Scenario regression | live 9/9 executed; heuristic 9/9 executed |
| RAG evaluation | dense/keyword/hybrid metrics recorded; RAGAS skipped |
| Observability | live Phoenix trace with parent-child investigation spans |
| End-to-end | live API IP-01-A and IP-05 plus console IP-01-A |

Exact live IP-01-A request:

```json
{
  "incident_id": "IP-01-A",
  "description": "Checkout latency and 503s on payment-service. The SQLAlchemy QueuePool on each replica is fully checked out; callers hit pool_timeout (30s). PostgreSQL still has spare server slots.",
  "affected_service": "payment-service",
  "environment": "production",
  "severity": "sev-1",
  "time_window_start": "2026-11-04T14:02:00Z",
  "time_window_end": "2026-11-04T14:47:00Z"
}
```

Live IP-01-A response summary: `planner_mode=qwen3`, `knowledge_status=ready`, `outcome=likely`, tools pool/pg_stat/logs, citations K1–K3 resolved, original `EVD-IP-01-A-*` IDs present.

Live IP-05 response summary: `planner_mode=qwen3`, `outcome=inconclusive`, health and HTTP tools executed, limitations included unknown provider charges and conflicting/missing telemetry.

Console: empty description showed “Scenario and description are required.” A completed IP-01-A run rendered outcome, planner, RCA, hypotheses, evidence, and Knowledge Base citations.

---

## H. Remaining risks

| Risk | Severity | Blocks |
| --- | --- | --- |
| IP-03 remains inconclusive against the evaluator’s confirmed family | Medium | Controlled demonstration of that family; not manual testing |
| Live reports did not hit ground-truth `pass_if` phrases | Medium | Portfolio claim of phrase-level RCA match |
| Hypothesis states often stay proposed/unresolved | Medium | Operator reading of hypothesis quality |
| F-19 validator does not check RCA entailment | Medium | Trust that a likely sentence matches observations |
| RAGAS not run | Low | Generation-quality measurement |
| Active embedding digest NULL until a justified reindex | Low | Strict model-fingerprint audits |
| Unused declared packages remain | Informational | None for runtime |
| Session-only console history | Informational | Multi-session review |
| Qwen3 can still emit invalid JSON; fallback is labeled | Medium | Unattended reliability if Ollama output regresses |
| RCA still uses numeric evidence cutovers | Medium | Novel incidents unlike the lab families |
| Not production-hardened: lab Phoenix auth off, synthetic telemetry only | High for production | Production deployment |

Manual testing and a controlled lab demonstration can proceed if IP-03, hypothesis updates, and `pass_if` gaps are disclosed. Production deployment should not proceed.

---

## I. Files changed

Created during remediation:

- `docs/audits/incidentpilot-remediation-baseline.md` — Phase 0 baseline
- `docs/audits/incidentpilot-remediation-plan.md` — verified fix plan
- `docs/audits/incidentpilot-remediation-report.md` — this report
- `docs/evaluation/reports/rag-retrieval-remediation-v1.{json,md}` — current retrieval metrics
- `docs/evaluation/reports/investigation-live-v1.{json,md}` — live Qwen3 scenario scores
- `docs/evaluation/reports/investigation-heuristic-remediation-v1.{json,md}` — heuristic regression scores
- `backend/app/investigation/timewindow.py` — UTC window normalization
- `backend/app/investigation/routing.py` — family routing and tool ranking
- `backend/app/investigation/rca.py` — evidence-based RCA
- `backend/app/investigation/llm.py` — bounded Qwen3 JSON client
- `backend/app/investigation/qwen.py` — live Qwen3 planner
- `backend/app/tools/catalog.py` — original catalog evidence IDs
- `backend/app/rag/retrieval/keyword.py` — sanitized OR tsquery
- `backend/tests/unit/test_routing_and_windows.py`
- `backend/tests/unit/test_evidence_contracts.py`
- `backend/tests/unit/test_qwen_planner.py`
- `backend/tests/unit/test_api_contracts.py`
- `backend/tests/unit/test_imports_and_keyword.py`
- `backend/tests/unit/test_rag_failure_and_citations.py`

Modified during remediation (non-exhaustive of the pre-existing uncommitted lab tree, but the files this work actually changed):

- Workflow, planner, evidence, report, context, prompts
- Tool adapters, parsers, args, store, package init
- RAG search, retrieval service, embeddings, pipeline, CLI
- Investigation schemas and API health/errors/investigation service
- Phoenix/tracing/compose
- Console UI, components, client
- Evaluation runner/CLI/tests
- README, AGENTS.md, architecture/setup/demo/eval/frontend docs

Deleted: none.

The original audit report was not overwritten. The RAG index, corpus, telemetry, and ground truth were not modified.

---

## J. Final verdict

**PARTIAL**

The core investigation workflow is functioning and was verified live: Qwen3 planning, retrieved knowledge, allowlisted tools, preserved evidence IDs, citation resolution, IP-05 inconclusive handling, Phoenix traces, and console rendering.

The verdict stays PARTIAL because investigation quality is not fully closed. IP-03 does not reach the evaluator’s expected family outcome, live reports missed `pass_if` phrases, hypothesis states are weakly updated, report validation is still structural, RAGAS was not run, and the active embedding digest is still NULL.

The system is suitable for lab demonstration with those limitations stated. It is not production-ready.
