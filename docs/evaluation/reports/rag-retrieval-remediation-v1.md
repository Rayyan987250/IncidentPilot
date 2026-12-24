# retrieval evaluation

- Dataset: `rag-eval-v1`
- Quality threshold: `None` (none by design)

No pass/fail quality gate. This is a baseline measurement.

## Index
- index_version_id: `d94189c1-6369-45eb-925f-32187d825053`
- index_version_number: `1`
- registry_hash: `84bb91ce17e3f8c07d6d99ed61d5499ac97e7bd58de42d3b79859dc67fe5f786`
- chunk_count: `138`
- document_count: `39`

## Configuration
- pipeline_version: `rag-phase4`
- embedding_model: `embeddinggemma`
- embedding_fingerprint: `149cfdf67fc2229e82ac3393706eae196f2394a49a74adde0b29e529b9671972`
- dense_k: `20`
- keyword_k: `20`
- rrf_k: `60`
- fused_top_k: `10`
- reranker_id: `noop_v1`
- context_target_tokens: `3000`
- context_max_tokens: `4000`
- max_chunks_per_document: `4`
- tokenizer: `incidentpilot_regex_v1`
- fts_config: `simple`
- distance: `cosine`

## Aggregate metrics
### dense
- precision@5: `0.35`
- precision@10: `0.2938`
- recall@5: `0.6354`
- recall@10: `0.9375`
- mrr: `0.8438`
- ndcg@10: `0.7932`

### keyword
- precision@5: `0.3`
- precision@10: `0.2125`
- recall@5: `0.5312`
- recall@10: `0.7396`
- mrr: `0.5889`
- ndcg@10: `0.5497`

### rrf
- precision@5: `0.425`
- precision@10: `0.3737`
- recall@5: `0.75`
- recall@10: `0.8229`
- mrr: `0.8542`
- ndcg@10: `0.7503`

### rerank
- precision@5: `0.425`
- precision@10: `0.3737`
- recall@5: `0.75`
- recall@10: `0.8229`
- mrr: `0.8542`
- ndcg@10: `0.7503`

### context
- precision@5: `0.425`
- precision@10: `0.3737`
- recall@5: `0.75`
- recall@10: `0.8229`
- mrr: `0.8542`
- ndcg@10: `0.7503`
- context_precision: `0.3737`
- context_recall: `0.8229`

- n_ok: `8`
## Failed cases
None.

