# UniQ — University Policy RAG System

A production-grade Retrieval-Augmented Generation system for university policy documents.
Runs **fully locally** — no API keys, no cloud services, $0 cost.

## Actual Stack

| Component | Technology |
|---|---|
| LLM | `llama3.2:1b` via [Ollama](https://ollama.com) (local, CPU) |
| Embeddings | `all-MiniLM-L6-v2` via SentenceTransformers (local, ~90 MB) |
| Reranker | `cross-encoder/ms-marco-MiniLM-L-6-v2` (local, ~117 MB) |
| Vector store | ChromaDB (persistent, cosine HNSW) |
| BM25 | rank-bm25 (in-memory, pickle-persisted) |
| UI | Streamlit with debug panel |
| Deployment | Docker Compose (multi-service) |

## Architecture

```
User Query
  ↓
[Optional] Query Rewriting (llama3.2:1b via Ollama)
  ↓
BM25 Retrieval (rank_bm25, top-20)   +   Vector Retrieval (ChromaDB, top-20)
  ↓                                              ↓
              RRF Fusion (k=60)
                    ↓
     Cross-Encoder Reranking (ms-marco-MiniLM-L-6-v2)
           raw logit → sigmoid → [0,1] relevance probability
                    ↓
            Top-K Context (default: 6 chunks)
                    ↓
       llama3.2:1b Answer Generation (via Ollama)
                    ↓
      Citation + Refusal Layer (threshold: relevance < 0.3)
```

## Quick Start (Docker — recommended)

```bash
# 1. Copy env (no keys needed)
cp .env.example .env

# 2. Add your policy documents (.pdf, .txt, .md) to:
data/documents/

# 3. Build and start (first run pulls llama3.2:1b ~1.3 GB)
docker-compose up --build -d

# 4. Index your documents (run once)
docker-compose exec rag-app python scripts/ingest.py

# 5. Open the UI
# http://localhost:8501
```

## Quick Start (local Python)

```bash
pip install -r requirements.txt
ollama pull llama3.2:1b
python scripts/ingest.py
streamlit run app/streamlit_app.py
```

## Running Tests

```bash
pytest tests/ -v
```

## Evaluation (RAGAS)

```bash
pip install ragas datasets
```

```python
from src.retrieval.pipeline import RetrievalPipeline
from src.bm25.bm25_index import BM25Index
from src.evaluation.synthetic_qa import generate_qa_pairs
from src.evaluation.evaluator import run_evaluation

pipeline = RetrievalPipeline()
bm25 = BM25Index(); bm25.load()
chunks = [(doc, meta, 1.0) for doc, meta in zip(bm25.documents, bm25.metadatas)]
qa_pairs = generate_qa_pairs(chunks)
scores = run_evaluation(qa_pairs, pipeline)
print(scores)
```

## Retrieval Ablation Benchmark

Proves whether each retrieval stage actually earns its place. Runs every query
through the pipeline once and derives four configurations from the shared
candidate pool (apples-to-apples), reporting Recall@k / MRR@k / nDCG@k plus a
refusal-gate check.

```bash
python scripts/ingest.py                      # build the index first
python scripts/build_eval_set.py --n 50       # generate known-item labels
python scripts/ablation.py --ks 1 3 5 10      # write data/eval/ablation_report.md
```

| Config | What it isolates |
|--------|------------------|
| `bm25_only` | lexical retrieval baseline |
| `vector_only` | dense retrieval baseline |
| `hybrid_rrf` | BM25 + Vector fused with RRF |
| `full_rerank` | hybrid + cross-encoder reranking |

Metric definitions live in `src/evaluation/retrieval_metrics.py` (pure, unit-tested).
Method: known-item retrieval — each question is generated from one chunk and that
chunk is the ground-truth label. Caveat: LLM-generated questions share vocabulary
with their source chunk, which somewhat flatters BM25.

## Project Structure

```
src/
  config/        — Pydantic settings (.env driven)
  ingestion/     — PDF / TXT / MD loaders with page-level metadata
  chunking/      — Token-based chunker (heading-aware for .md files)
  vectorstore/   — ChromaDB + SentenceTransformers embeddings
  bm25/          — BM25Okapi index (rank_bm25, pickle-persisted)
  retrieval/     — Hybrid pipeline + RRF fusion
  reranker/      — Cross-encoder with sigmoid score calibration
  llm/           — Query rewriter + answer generator (Ollama)
  prompts/       — System + answer prompt templates
  evaluation/    — RAGAS evaluator + synthetic QA generator
  utils/         — JSON structured logger

app/
  streamlit_app.py   — Chat UI with source citations and debug panel

scripts/
  ingest.py      — CLI ingestion entrypoint

tests/           — pytest: chunking, RRF fusion, retrieval, refusal
```

## Key Design Decisions

See [DECISIONS.md](DECISIONS.md) for full rationale.

| Decision | Choice | Why |
|---|---|---|
| Hybrid retrieval | BM25 + ChromaDB | BM25 = exact keywords; vector = semantics |
| Fusion | RRF (k=60) | Score-scale-agnostic; no calibration needed |
| Reranker score | logit → sigmoid | Maps unbounded logit to calibrated [0,1] probability |
| LLM | llama3.2:1b via Ollama | Zero cost, fully local |
| Refusal gate | relevance probability < 0.3 | Calibrated threshold on sigmoid output |
| Query rewriting | Off by default | Adds one LLM call; toggle in sidebar |

## Performance Notes

- **Dominant latency:** cross-encoder on CPU (~0.5–2s) + LLM generation (~5–20s on CPU with 1b model)
- **Embeddings:** ~50ms per query on CPU
- **BM25 + ChromaDB lookup:** negligible at corpus sizes up to ~10k chunks
