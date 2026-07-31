# Per-Stage Latency

Measured over 30 real queries on CPU (local, no GPU). Times are wall-clock per query; embedding and reranker models were warm.

| Stage | Avg | Median | P95 |
|-------|----:|-------:|----:|
| BM25 lexical | 1.0 ms | 0.9 ms | 1.2 ms |
| Vector (embed + ANN) | 59.9 ms | 56.6 ms | 70.7 ms |
| RRF fusion | 0.2 ms | 0.2 ms | 0.2 ms |
| Cross-encoder rerank | 3090.5 ms | 3108.0 ms | 3498.6 ms |
| **Retrieval total** | 3151.6 ms | 3165.4 ms | 3550.3 ms |

The **cross-encoder is 98% of retrieval latency** — the single most expensive retrieval stage by a wide margin, and the reason the skip-on-agreement path exists at all. Whether skipping it is worth the retrieval quality it costs is answered separately in `calibration_report.md`, not here; this file only measures the cost side.

_LLM generation not timed here — run with `--with-generation` against a live Ollama to measure it. It dominates end-to-end latency, so retrieval optimisation matters most for the non-generation path (search, citations, re-ranking preview)._