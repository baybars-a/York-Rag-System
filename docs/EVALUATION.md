# Evaluation Methodology

Everything here is reproducible from `scripts/`; results land in `data/eval/`.

---

## The config bug that invalidated every number

This section exists because it is the most useful thing in this document. Every
benchmark below was regenerated after it; nothing was carried forward.

### What was wrong

`chunker.py` sized chunks at 1000 tokens of `cl100k_base` — OpenAI's BPE
tokenizer. No model in this system is an OpenAI model. The chunks are consumed by:

- `all-MiniLM-L6-v2`, which truncates at **256 WordPiece tokens**
- `ms-marco-MiniLM-L-6-v2`, which truncates at 512

1000 cl100k tokens is roughly 700 WordPiece tokens, so the median chunk was
~2.7× the embedder's limit. **The tail of nearly every chunk was discarded before
embedding and could never be retrieved by vector search**, and the cross-encoder
was scoring relevance on a fraction of the text it appeared to be reading.

Nothing failed. `sentence-transformers` truncates silently by design — that is
the correct library behaviour, and it is exactly what makes the bug invisible.
There was no exception, no warning, no failing test. The index was simply wrong,
and every measurement taken on it was faithfully reporting a broken pipeline.

### Before and after

| | Before | After |
|---|---|---|
| Tokenizer used for sizing | `cl100k_base` (OpenAI) | `all-MiniLM-L6-v2` (the embedder's own) |
| Nominal chunk size | 1000 | 200 |
| Median chunk, in embedder tokens | ~700 | 202 |
| Max chunk, in embedder tokens | far above 256 | **206** |
| Chunks exceeding the 256 limit | ~88% | **0** |
| Chunks in the index | ~1,100 | 2,864 |
| End-to-end success (n=36) | 28% | **44%** |
| Reranker demotions | 28% | 17% |

### What it did to the conclusions

Two findings had been written up as measured negative results. Both **reversed**:

| Claim, pre-fix | Post-fix |
|---|---|
| "The cross-encoder is net-negative for recall" (0.53 RRF-only vs 0.43 reranked) | No longer negative; the difference moved inside the noise |
| "The fitted gate threshold degenerates to τ ≈ 0.001 on every fold" | It does not; τ is meaningful on every fold |

Both were artefacts of truncation, and both were *correct measurements of the
system as it actually was*. A cross-encoder shown the first third of each chunk
really does demote the right answer. A signal that degraded really does have
nothing to threshold on. The measurements were not sloppy — the thing being
measured was broken.

### What was changed so it cannot recur

`Settings` now refuses to construct if `chunk_size` exceeds the embedding model's
usable context:

```python
limit = self.embedding_max_seq_length - 2   # leave room for [CLS]/[SEP]
if self.chunk_size > limit:
    raise ValueError(...)
```

A misconfiguration that previously produced a quietly degraded index now fails at
startup. `tests/test_e2e_pipeline.py` additionally asserts the invariant against a
real built index, so a change to the chunker that reintroduces truncation fails
CI rather than silently costing recall.

### The transferable lesson

A silent-truncation bug is invisible to unit tests, invisible to integration
tests that mock the embedder, and invisible in the output — the system returns
plausible answers the whole time. What surfaced it was checking a *property of the
artefact* rather than a property of the code: tokenize the stored chunks with the
model that consumes them and count how many exceed its limit. That check now runs
in CI. It is worth asking of any retrieval system whose numbers you are about to
trust, including your own.

---

## Why the eval set was the binding constraint

At n=36 in-scope questions, a 95% interval on a rate is roughly ±16 points. The
differences this project actually needs to decide — hybrid vs dense-only,
reranker vs no reranker — measured 0–5 points. **No amount of careful analysis
recovers signal that the sample size cannot support.** Every "the intervals
overlap, so we cannot say" in an earlier version of this document was the same
finding restated: the eval set, not the retrieval stack, was the bottleneck.

So the set was enlarged before any further conclusions were drawn from it.

## The eval sets

| Set | Built by | Question style | Verification | Label |
|---|---|---|---|---|
| `qa_handwritten.json` | hand-authored | human, deliberately paraphrased | human | source **document** → all its chunk ids |
| `qa_generated.json` | `generate_eval_set_v2.py` | LLM, instructed to paraphrase | **verbatim span match** + filters | same |
| `qa_combined.json` | both, concatenated | mixed | mixed | same |
| `qa_eval.json` | `build_eval_set.py` (legacy) | LLM, written *from* a chunk | none | that positional chunk |

### How the generated questions are verified

The model is asked for a question **and** a verbatim span from the source that
answers it. The span is then checked by exact string match against the document.
This is deterministic, costs no extra inference, and rejects the dominant failure
mode — a plausible-sounding question the document does not actually answer. It is
strictly stronger than asking a second LLM "is this answerable?", which is itself
unreliable and doubles the cost.

Three filters run on every candidate:

1. **SPAN** — the quoted span must appear verbatim in the source document.
2. **OVERLAP** — the question's content words must not overlap the source too
   heavily (cutoff 0.55). A question that reuses the policy's vocabulary is a
   lexical giveaway that flatters BM25 and would contaminate the very comparison
   this set exists to settle.
3. **SHAPE** — a real question, sane length, and not a meta-question about "the
   document" (the asker has not seen it).

**This set is not human-verified.** Span-matching proves the document contains the
quoted text and that the model believed it answers the question; it does not prove
a human would agree the question is well-posed. The hand-written questions remain
the higher-trust subset, both are compiled separately, and any result that differs
between them is reported as differing rather than averaged away.

### Guarding against the bias this method could introduce

LLM-generated questions are written *from* the source, so they tend to reuse its
vocabulary — precisely the flaw the legacy `build_eval_set.py` set admits to. If
that bias were present here it would inflate BM25 and invert the lexical-vs-dense
conclusion. `scripts/eval_set_stats.py` measures it directly, comparing mean
question↔source lexical overlap between the hand-written and generated sets with
bootstrap intervals. Results: `data/eval/eval_set_stats.md`. The comparison is run
before the component decisions are believed, not after.

### Out-of-scope probes

The out-of-scope side was 6 probes, which cannot support a percentage: a rate over
6 observations has a 95% interval spanning most of the range. It was expanded to
40 and deliberately made harder — not just obvious off-topic questions, but:

- other institutions' policies on in-corpus topics (U of T, McGill, UBC)
- external legislation (Ontario ESA, the Charter) rather than York policy
- live operational facts (parking availability, office hours, term dates)
- plausibly-worded but non-existent York policies
- prompt-injection and data-exfiltration probes
- questions the corpus describes the *process* for but cannot answer the
  *outcome* of ("will I win my grade appeal?")

Every rate below carries `n` and a 95% interval
(`src/evaluation/stats_utils.py`: Wilson for proportions, percentile bootstrap for
means).

## Deciding whether a component earns its place

Reporting two marginal rates and noting that their intervals overlap is not a
decision — and at n=36 two 78% rates will *always* overlap, so that framing can
never conclude anything. `scripts/decide_components.py` asks the sharper question.

Both configurations run on the **same** queries, so the comparison is paired.
McNemar's exact test then looks only at the *discordant* queries — the ones where
toggling the component changed the outcome — and ignores the rest, which carry no
information about it. That is dramatically more powerful than comparing marginals
at this sample size.

The decision rule accounts for cost, not just significance:

| Outcome | Verdict |
|---|---|
| Component wins, p < 0.05 | **KEEP** — the latency is bought and paid for |
| Component loses, p < 0.05 | **REMOVE** — clean negative result |
| Not significant, component is expensive | **REMOVE** — on cost grounds |
| Not significant, component is ~free | **KEEP** — removing it buys nothing |

The third row is the one that matters. **The burden of proof sits with the
expensive component.** Something that cannot be shown to help and consumes most of
the retrieval budget should go; "retained behind a flag pending further
evaluation" is a way of never paying that bill. Results:
`data/eval/component_decisions.md`.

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
