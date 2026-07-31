# Evaluation Methodology

Everything here is reproducible from `scripts/`; results land in `data/eval/`.

> **All numbers were regenerated after the chunking fix (ADR-10).** Chunks were
> previously sized with a tokenizer no model in the system used, so most of every
> chunk was truncated before embedding. Every measurement taken before that fix is
> void and has been discarded.

## The two eval sets

| Set | Built by | Question style | Label | Use |
|---|---|---|---|---|
| `qa_handwritten.json` | `build_handwritten_eval.py` | hand-written, deliberately paraphrased | source **document**, expanded to all its chunk ids | headline |
| `qa_eval.json` | `build_eval_set.py` | LLM-generated *from* a chunk | that positional chunk | secondary |

The auto-generated set has two problems it states openly: questions reuse their
source chunk's vocabulary (which flatters BM25), and a positional chunk id is a
label no human can assign reliably. The hand-written set fixes both — a human can
say "this policy answers the question", and paraphrasing removes the lexical
overlap. It is the headline set for that reason.

**Sizes.** 36 in-scope, 40 out-of-scope. The out-of-scope side was 6 probes, which
cannot support a percentage: a rate over 6 observations has a 95% interval
spanning most of the range. It was expanded to 40 and deliberately made harder —
not just obvious off-topic questions, but:

- other institutions' policies on in-corpus topics (U of T, McGill, UBC)
- external legislation (Ontario ESA, the Charter) rather than York policy
- live operational facts (parking availability, office hours, term dates)
- plausibly-worded but non-existent York policies
- prompt-injection and data-exfiltration probes
- questions the corpus describes the *process* for but cannot answer the
  *outcome* of ("will I win my grade appeal?")

It is still small. Every rate below carries `n` and a 95% interval
(`src/evaluation/stats_utils.py`: Wilson for proportions, percentile bootstrap for
means).

## Failure-mode analysis

```bash
python -m scripts.build_handwritten_eval   # resolve documents -> chunk_id labels
python -m scripts.error_analysis --k 5     # -> data/eval/error_analysis.md
```

Every question lands in exactly one mechanically-defined bucket — no human
judgement enters the classification:

| Outcome | Meaning |
|---|---|
| `success` | relevant chunk in top-k **and** refusal gate open |
| `false_refusal` | relevant chunk in top-k, but gate closed |
| `rerank_demotion` | relevant chunk was in the candidate pool; the cross-encoder ranked it out |
| `retrieval_miss` | neither BM25 nor vector surfaced a relevant chunk at all |

### Results (36 in-scope, k = 5, fixed 0.3 gate)

![Failure-mode breakdown](img/failure_modes.png)

| Outcome | Count | % | 95% CI |
|---|---:|---:|:---:|
| success | 16 | 44% | [30%, 60%] |
| false_refusal | 13 | 36% | [22%, 52%] |
| rerank_demotion | 6 | 17% | [8%, 32%] |
| retrieval_miss | 1 | 3% | [0%, 14%] |

**Retrieval is not the bottleneck.** 35/36 questions have the correct policy
somewhere in the candidate pool. The gate and the reranker account for 95% of the
failures between them.

**Hybrid retrieval earns its place, asymmetrically.** Of the 20 failing in-scope
questions, 7 had the answer in the vector candidate list only and 0 in the BM25
list only. Dense retrieval is doing the heavy lifting on paraphrased queries;
BM25's contribution is real but smaller than the symmetric framing suggests.

### Out-of-scope refusal (n = 40)

| Outcome | Count | % | 95% CI |
|---|---:|---:|:---:|
| correct refusal | 28 | 70% | [55%, 82%] |
| false answer | 12 | 30% | [18%, 45%] |

This is the single most important correction in this document. The previous
version of this project reported **100% out-of-scope refusal on 6 probes**. On 40
harder probes it is 70% — the gate answers roughly a third of questions it has no
evidence for. The old number was not wrong arithmetic; it was six easy questions
reported as a rate.

## Retrieval ablation

```bash
python -m scripts.ablation --eval data/eval/qa_handwritten.json --ks 1 3 5 10
```

Runs each query through the pipeline once and derives four configurations from the
shared candidate pool, so the comparison is apples-to-apples:

| Config | What it isolates |
|---|---|
| `bm25_only` | lexical retrieval baseline |
| `vector_only` | dense retrieval baseline |
| `hybrid_rrf` | BM25 + vector fused with RRF |
| `full_rerank` | hybrid + cross-encoder reranking |

### Which metric is the headline, and why it changed

**Hit-rate@k** — "did a chunk from the correct source document surface in the
top-k?" — is the headline. **Recall@k is structurally capped** under document-level
labels and must not be compared across runs with different chunk sizes.

`recall_at_k` divides by `|relevant|`, and `relevant` here is *every chunk of the
target document*. Chunks are now 200 tokens instead of a nominal 1000, so a
document owns roughly 5× more chunks — an average of 14.1, up from ~4. That alone
drops recall@5 from a ceiling of ~1.0 to a ceiling of 5/14.1 ≈ 0.35, with no change
in retrieval quality whatsoever. A retriever that puts the correct document at
rank 1 and fills the rest of the top-5 with it still scores ≈0.35.

This is why the recall numbers in this repo's history are not comparable to each
other, and why quoting "Recall@5 = 0.528 → 0.17" as a regression would be wrong.
Hit-rate@k has no such dependence on chunk granularity. Both are reported;
`recall_at_k`'s docstring carries the same warning.

![Hit-rate by retrieval mode](img/retrieval_modes.png)

Every mode except BM25-only lands on the same hit-rate@5 with overlapping
intervals: dense retrieval accounts for the result, and neither fusing BM25 nor
reranking is distinguishable from it at n=36. See ADR-1 in
[DECISIONS.md](../DECISIONS.md) for why BM25 is retained anyway.

Metric definitions are in `src/evaluation/retrieval_metrics.py` (pure,
unit-tested). Current results: `data/eval/ablation_report.md`.

## Gate threshold fitting

```bash
python -m scripts.calibrate_gate --k 5 --folds 6
```

6-fold stratified cross-validation; every non-baseline number is measured on the
held-out fold, so a threshold is never scored on the data that chose it.

> This fits a decision **threshold**. It is not probability calibration. The
> cross-encoder score is a sigmoid-rescaled ranking logit; calling it "calibrated"
> would require Platt scaling or isotonic regression validated with a reliability
> diagram and ECE/Brier scores, none of which is done here.

![Gate threshold](img/gate_calibration.png)

The script detects and reports **threshold degeneracy**: when every fold selects
τ ≈ 0, the fitted "gate" is just "always answer", which means the signal has no
separating power rather than that a good threshold was found. Current results:
`data/eval/calibration_report.md`.

## Rerank policy comparison

Compares RRF-only, always-on rerank, and the adaptive policy at k=5 over in-scope
questions, with bootstrap intervals: `data/eval/calibration_report.md`. The
intervals overlap, so treat the ordering as suggestive. Adaptive and always-on
rerank are currently identical to three decimal places.

## Per-stage latency

```bash
python -m scripts.latency_benchmark --n 30                    # retrieval only
python -m scripts.latency_benchmark --n 30 --with-generation  # needs live Ollama
```

![Per-stage latency](img/latency_stages.png)

Current results: `data/eval/latency_report.md`.

## RAGAS (optional, not part of the default workflow)

```bash
pip install ragas datasets
```

RAGAS defaults to OpenAI for its judge LLM, so this needs an `OPENAI_API_KEY` and
is the one component that breaks the project's "$0, fully local, no API keys"
property. `src/evaluation/evaluator.py` raises with an explanatory message rather
than failing at import when the extras are absent.

## Regenerating the charts

```bash
python -m scripts.plot_benchmarks   # reads data/eval/*.json -> docs/img/*.png
```

No numbers are hard-coded in the plotting script.
