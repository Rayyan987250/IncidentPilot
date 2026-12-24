# Evaluation plan

## RAG retrieval (Phase 7)

Dataset: `data/evaluation/rag/v1/retrieval-cases.yaml` (`rag-eval-v1`).

Measured at dense, keyword, RRF, NoOp rerank, and assembled context:

- Precision@5 / @10
- Recall@5 / @10
- MRR
- nDCG@10
- Context precision / recall (document IDs in `[K#]` citations)

CLI: `python -m app.rag.cli evaluate`

Reports: `docs/evaluation/reports/rag-retrieval-baseline-v1.{json,md}`

No quality threshold until a baseline is reviewed.

## RAG generation (Phase 7 wiring, Phase 10 answers)

Dataset: `data/evaluation/rag/v1/generation-cases.yaml`.

RAGAS metrics (faithfulness, answer relevancy, context precision/recall) are configured against `OLLAMA_CHAT_MODEL`. Default pytest does **not** call RAGAS. `--ragas` is explicit and still not treated as ground truth.

## Investigation scenarios (Phase 11)

Dataset: `data/evaluation/investigation/v1/cases.yaml` (`investigation-eval-v1`).

Scoring loads `data/scenarios/ground_truth/` **only as an evaluator**. Those files are not ingested and are not readable by diagnostic tools.

Measured without a quality gate:

- Outcome alignment (`confirmed_root_cause` vs `likely`/`confirmed`; IP-05 must stay inconclusive)
- Tool recall vs expected allowlisted tools
- `pass_if` / `fail_if` phrase hits from ground truth
- Hard fails: GT/secret leak, evaluator `EVD-IP-*` citations, confirmed RCA on IP-05

CLI: `python -m app.rag.cli evaluate-investigation`

Live Qwen3 + retrieved knowledge: `python -m app.rag.cli evaluate-investigation --live`

Reports: `docs/evaluation/reports/investigation-baseline-v1.{json,md}` for the heuristic suite. Live scores are written to `docs/evaluation/reports/investigation-live-v1.{json,md}`.

Default pytest uses the heuristic planner and unused knowledge (no Ollama). RAGAS remains optional and is reported as skipped when not run.
