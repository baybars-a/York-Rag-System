# UniQ — University Policy RAG System

A production-grade Retrieval-Augmented Generation system for university policy documents.

## Architecture

```
User Query
  ↓
Query Rewriting (GPT-4o-mini)
  ↓
BM25 Retrieval (rank_bm25, top-20)     Vector Retrieval (ChromaDB, top-20)
  ↓                                           ↓
              RRF Fusion (k=60)
                    ↓
         Cross-Encoder Reranking (ms-marco-MiniLM-L-6-v2)
                    ↓
            Top-K Context (5-8 chunks)
                    ↓
       GPT-4o-mini Answer Generation
                    ↓
          Citation Formatting Layer
```

## Quick Start

### 1. Clone and configure
```bash
cp .env.example .env
# Edit .env and set OPENAI_API_KEY
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Add documents
```bash
# Place PDF, TXT, or MD files in:
data/documents/
```

### 4. Run ingestion
```bash
python scripts/ingest.py
```

### 5. Launch the UI
```bash
streamlit run app/streamlit_app.py
```

## Docker

```bash
cp .env.example .env   # set OPENAI_API_KEY
# Place documents in data/documents/
docker-compose up --build
# Then open http://localhost:8501
# Run ingestion inside container:
docker-compose exec rag-app python scripts/ingest.py
```

## Running Tests

```bash
pytest tests/ -v
```

## Evaluation (RAGAS)

```python
from src.retrieval.pipeline import RetrievalPipeline
from src.evaluation.synthetic_qa import generate_qa_pairs
from src.evaluation.evaluator import run_evaluation

pipeline = RetrievalPipeline()
# chunks from your index:
chunks = [(doc, meta, score) for ...]
qa_pairs = generate_qa_pairs(chunks)
scores = run_evaluation(qa_pairs, pipeline)
print(scores)
```

## Project Structure

```
src/
  config/        — Pydantic settings
  ingestion/     — PDF/TXT/MD loaders
  chunking/      — Token-based metadata-aware chunking
  vectorstore/   — ChromaDB + OpenAI embeddings
  bm25/          — BM25Okapi index (rank_bm25)
  retrieval/     — Full hybrid pipeline + RRF fusion
  reranker/      — Cross-encoder reranker
  llm/           — Query rewriter + answer generator
  prompts/       — Prompt templates
  evaluation/    — RAGAS evaluator + synthetic QA
  utils/         — JSON structured logger

app/
  streamlit_app.py   — Chat UI with debug mode
  styles/            — Custom CSS

scripts/
  ingest.py      — CLI ingestion entrypoint

tests/           — pytest unit tests
```

## Performance Notes

- Embedding model: `text-embedding-3-small` (fast, cost-effective, 1536 dims)
- Generation: `gpt-4o-mini` (fast, cheap, sufficient for grounded Q&A)
- ChromaDB cosine similarity with HNSW index
- Cross-encoder adds ~50-200ms latency but improves precision significantly
- Target faithfulness: >= 0.90 (RAGAS)
