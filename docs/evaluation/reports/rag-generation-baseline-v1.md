# RAG generation evaluation

- Dataset: `rag-eval-v1`
- Quality threshold: `None` (none by design)

Generation answers come from the investigation workflow (Phase 10). This report records dataset identity and RAGAS configuration only unless --ragas is set.

## Configuration
- library: `ragas`
- metrics: `['faithfulness', 'answer_relevancy', 'context_precision', 'context_recall']`
- evaluator_model: `qwen3:4b`
- embedding_model: `embeddinggemma`
- note: `LLM-based evaluation is not ground truth. Default pytest does not call RAGAS.`

## Failed cases
None.

## RAGAS
- status: `skipped`
- reason: `ragas_disabled`

