# Contributing

## Setup

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
python -m scripts.ingest

cd web && npm ci && cp .env.example .env && npx prisma migrate dev
```

## Before opening a PR

```bash
ruff check src api scripts tests app
mypy src api
TESTING=1 pytest tests -q

cd web && npx tsc --noEmit && npx eslint . && npm test
```

CI runs exactly these commands.

## Commit messages

[Conventional Commits](https://www.conventionalcommits.org/) — see
`.commitlintrc.yml`.

```
fix(retrieval): gate RRF scores on the RRF scale
feat(api): add cursor pagination to /conversations
docs(readme): correct the reported test count
```

## Things worth knowing before you change retrieval

- **Chunk size is denominated in the embedding model's tokenizer.** It must stay
  below `settings.embedding_max_seq_length - 2`, or chunks are silently truncated
  before embedding. `Settings` enforces this at construction.
- **Scores are not interchangeable across stages.** Every stage emits a
  `ScoredChunk` carrying its `ScoreType`; BM25, cosine, RRF and cross-encoder
  scores live on different scales. Never compare a raw score against a threshold
  without checking its type — `src/llm/generator.py::gate_threshold_for` is the
  single place that maps a scale to a threshold.
- **Chunk ids are content hashes.** Changing the chunker's output changes every
  id, which invalidates the `relevant_chunk_ids` labels in `data/eval/`. Re-run
  `scripts/build_handwritten_eval.py` and every benchmark after such a change.
- **Any change to chunking, embedding, or ranking invalidates the published
  numbers.** Re-run `scripts/ablation.py`, `scripts/error_analysis.py` and
  `scripts/calibrate_gate.py`, and update the README table in the same PR.

## Reporting numbers

Every rate in a report or the README carries `n` and a 95% confidence interval
(`src/evaluation/stats_utils.py`). The eval set is small; an interval is the
difference between a measurement and a guess.
