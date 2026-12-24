# IncidentPilot remediation plan

Verified against current code before implementation. Audit proposed fixes were treated as hypotheses.

| ID | Root cause | Files | Proposed fix | Depends | Tests | Risk | Architecture / data |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F-07 | Substring token `queue` matches `QueuePool` | `planner.py` | Word-boundary routing; QueuePool is pool terminology | none | routing unit tests | Low | No data change |
| F-08 | Payment keywords fill the 4-tool cap before provider charges | `planner.py` | Rank family-specific tools first; keep cap at 4 | F-07 | IP-02 routing tests | Low | No |
| F-10/F-11 | Naive datetimes compared to aware telemetry; planner never passes windows | `parsers.py`, `planner.py`, `context.py`, console client | Normalize to UTC; naive timestamps assumed UTC with an explicit limitation; pass windows to tools | none | time-window tests | Medium | API contract tightens invalid ranges |
| F-04 | pg_stat adapter keeps only counts | `adapters.py` | Preserve redacted backend rows and durations | none | tool field tests | Medium | Evidence payload grows |
| F-13 | Catalog IDs never copied; ADR-013 forbids EVD-IP in report citations | `evidence.py`, adapters, catalog reader | Attach matching catalog IDs to `original_evidence_ids`; keep report citations as EVD-TOOL | F-04 | evidence ID tests | Medium | Does not change catalog files |
| F-02 | Planner ignores knowledge; live planner is heuristic | workflow, planner, Qwen client | Pass structured passages to Qwen3; knowledge is not incident proof | F-01 | planner context tests | High | Live path changes |
| F-06 | `InvestigationResult` omits knowledge payload | schemas, workflow, console | Return citations, titles, excerpts, index version | F-02 | API/console contract tests | Medium | Response contract expands |
| F-05 | `plainto_tsquery` ANDs all terms | `search.py` | PostgreSQL OR `to_tsquery` over sanitized tokens | none | keyword retrieval tests | Medium | No reindex |
| F-15 | Bare `except Exception` drops error category | `investigation_service.py`, workflow | Log safe error code; keep `retrieval_failed` distinct | none | RAG failure tests | Low | No |
| F-01/F-03 | Live default is HeuristicPlanner; RCA is overflow-only | planner, new Qwen planner, RCA | Qwen3 structured plan/evaluate/report; labeled heuristic fallback; evidence-based RCA | F-02, F-04, F-12 | planner/RCA/workflow tests | High | Approved Qwen3 path |
| F-12 | Prometheus/Rabbit tools keep last sample only | adapters, parsers | Windowed first/last/min/max/delta summaries | F-10 | temporal tool tests | Medium | No telemetry rewrite |
| F-09 | Register uses gRPC against HTTP `:6006`; Phoenix 23 auth rejects unauthenticated OTLP | phoenix config, compose | HTTP `/v1/traces`; lab compose `PHOENIX_ENABLE_AUTH=false` | none | real span export | Medium | Phoenix container recreate |
| F-17 | Only RAG spans exist | workflow, tools, tracing | Investigation/tool/LLM spans | F-09 | span unit tests | Low | No |
| F-18 | Eval uses unused knowledge and heuristic planner | evaluation runner | Score live planner separately; keep RAGAS optional and honest | F-01 | eval tests | Medium | GT stays evaluator-only |
| F-14 | No `RequestValidationError` handler | `errors.py` | Stable `{error,type,code,details}` | none | API error tests | Low | 422 shape changes |
| F-16 | Health does not check models, pgvector, or active index | `health.py` | Add `/health/ready` | none | health tests | Low | New endpoint |
| F-20 | Package `__init__` imports create a cycle | `tools/__init__.py`, `investigation/__init__.py` | Stop eager imports | none | import tests | Low | No |
| F-21 | IP-05 routing depends on conflict keywords | routing | Coverage tools from context, not scenario answers | F-07 | IP-05 routing tests | Medium | IP-05 stays inconclusive |
| F-22/F-23 | Console omits fields; settings imply Qwen3 is unused/used incorrectly | console | Render knowledge, original IDs, limitations; accurate labels | F-06 | console formatter tests | Low | No |
| F-24 | Docs still describe heuristic/Phase 0 | docs | Update after verification | all | n/a | Low | Docs only |
| F-25 | Digest never fetched | embeddings, pipeline, validate-index | Record digest on future ingest; current NULL digest is not a live mismatch | none | fingerprint tests | Low | No reindex now |
| F-26 | Catalog readable via path resolver | `store.py` | Allow catalog reads only through catalog helper; keep GT blocked | F-13 | path tests | Low | No |
| F-27 | Some LlamaIndex packages unused | pyproject | Keep LLM package because Qwen3 will use it; do not remove others without proof | F-01 | import tests | Low | No |
| F-28 | Session history is intentional | docs | Document only | none | n/a | Low | No persistence |

Implementation order: Phase 1 tools/evidence, Phase 2 RAG/citations, Phase 3 Qwen3, Phase 4 observability, Phase 5 API/console, Phase 6 remaining items, then regression and one live investigation.
