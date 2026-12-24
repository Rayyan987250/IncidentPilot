# Phase 2 — corpus chunking report

No embeddings were generated. Tokenizer is a local regex budget counter, not EmbeddingGemma.

| Setting | Value |
|---|---|
| Strategy | `hierarchical_markdown_v1` |
| Tokenizer | `incidentpilot_regex_v1` |
| Target / max / min / overlap | 500 / 700 / 100 / 75 |
| Documents | 39 |
| Chunks | 138 |
| Token min / median / max | 18 / 59 / 406 |
| Chunks over max | 0 |

| document_id | chunks | min tokens | max tokens |
|---|---:|---:|---:|
| ARC-DB-001 | 4 | 64 | 197 |
| ARC-EXT-001 | 3 | 21 | 153 |
| ARC-IP-MAP-001 | 2 | 67 | 265 |
| ARC-NOT-001 | 3 | 34 | 279 |
| ARC-OBS-001 | 5 | 52 | 329 |
| ARC-ORD-001 | 4 | 51 | 118 |
| ARC-PAY-001 | 5 | 62 | 277 |
| ARC-Q-001 | 2 | 91 | 406 |
| ARC-SYS-001 | 7 | 42 | 228 |
| CO-CFG-001 | 4 | 34 | 175 |
| CO-DEP-001 | 1 | 277 | 277 |
| CO-INV-001 | 1 | 364 | 364 |
| CO-OVERVIEW-001 | 3 | 75 | 107 |
| DEP-001 | 1 | 41 | 41 |
| DEP-002 | 1 | 78 | 78 |
| DEP-003 | 1 | 85 | 85 |
| DEP-004 | 1 | 43 | 43 |
| DEP-005 | 1 | 34 | 34 |
| PM-NOT-2024-08-12 | 5 | 18 | 53 |
| PM-NOT-2025-04-18 | 4 | 19 | 50 |
| PM-ORD-2025-01-09 | 6 | 18 | 60 |
| PM-PAY-2024-06-18 | 10 | 24 | 63 |
| PM-PAY-2025-03-02 | 4 | 29 | 59 |
| PM-PLT-2024-09-30 | 4 | 27 | 52 |
| POL-ESC-001 | 1 | 70 | 70 |
| POL-EVD-001 | 1 | 135 | 135 |
| POL-IR-001 | 1 | 84 | 84 |
| POL-LOG-001 | 1 | 105 | 105 |
| POL-SAFE-001 | 1 | 69 | 69 |
| POL-SEC-001 | 1 | 106 | 106 |
| POL-SEV-001 | 1 | 125 | 125 |
| RUN-GEN-001 | 3 | 27 | 133 |
| RUN-GEN-002 | 5 | 25 | 123 |
| RUN-NOT-001 | 6 | 29 | 145 |
| RUN-ORD-001 | 6 | 40 | 162 |
| RUN-ORD-002 | 3 | 29 | 84 |
| RUN-PAY-001 | 13 | 21 | 155 |
| RUN-PAY-002 | 10 | 26 | 140 |
| RUN-PAY-003 | 3 | 34 | 99 |
