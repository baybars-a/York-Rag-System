# Current engineering decisions

These decisions supersede the earlier experiments below. Read the [current evaluation method](docs/EVALUATION.md) before interpreting older results.

- Use one paired, immutable search generation. A stable source ID is the POSIX path relative to the document root. Content revision, page, occurrence, offset and window text contribute to the ID. Extracted PDF positions are per page. Text positions are Unicode character offsets into the original decoded source. Use LF checkout for the tracked corpus.
- Run one publisher at a time. Build with python -m scripts.ingest and retain old generations. Supply --allow-delete followed by each exact missing relative source only after confirming removal. Rename requires confirmation of the old path. To recover an approved generation, use python -m scripts.ingest --rollback GENERATION with its 32-character directory name. No automated generation cleanup is performed. Protect retained data and stop old readers before reclamation.
- The serving default retains the cross-encoder and its own gate. The cached model weights measured about 90.87 decimal MB. Model size excludes dependencies and caches. A ranking-only cost rule cannot justify removing the score used by the serving gate. Fusion-only fallback uses experimental dense similarity and stays off.
- Policy text comes directly from a local snapshot. The model selects anchors, never the location or URL. A URL needs a successful matching scrape record and an exact document header. Location checks do not verify relevance, current applicability or legal authority.
- The production-style web path uses SQLite, an explicit browser origin and revocable sessions. Full turn history does not enter the model. Only owner-confirmed deletion removes saved history. No automated retention job runs.

<details>
<summary>Historical decisions and measurements before the paired index</summary>

# Design Decisions

Architecture Decision Records for the retrieval system. Each entry states the
decision, what else was on the table, and — where it matters most — the
**evidence** that drove it. Several were *reversed* after measurement; those are
the interesting ones.

Reproduce every number below with the scripts in `scripts/`; results land in
`data/eval/`.

> **Status of the numbers.** Chunking was rebuilt (ADR-10) and the whole corpus
> re-ingested, which invalidates every measurement taken before that change. The
> figures quoted here are regenerated from the current index. Sample sizes are
> small (36 in-scope, 40 out-of-scope questions) and every reported rate carries a
> 95% confidence interval — differences narrower than those intervals are not
> established.

---

## ADR-1 — Hybrid retrieval (BM25 + dense) — retained, but *not* on the evidence originally claimed

**Decision.** Retrieve with BM25 *and* a dense vector index, fuse the results.

**Alternatives.** Dense-only (the common default); lexical-only.

**What was claimed.** That the two retrievers fail on different queries and each
rescues the other, making hybrid a measured win.

**What the re-run actually shows.** Hit-rate@5 on the hand-written set:

| Mode | Hit-rate@5 | 95% CI |
|---|---:|:---:|
| `bm25_only` | 50% | [33%, 67%] |
| `vector_only` | 78% | [64%, 92%] |
| `hybrid_rrf` | 78% | [64%, 89%] |
| `full_rerank` | 78% | [64%, 92%] |

Hybrid does **not** beat dense alone — they are identical. And the rescue
direction is one-way: of the failing in-scope questions, 7 had the answer only in
the vector candidate list and **0** only in the BM25 list. The original claim of
mutual rescue was true in one direction only, and the version of it in earlier
revisions of this document overstated the case.

**Why it is retained anyway, stated as a hypothesis rather than a result.** BM25
costs 0.9 ms of a 3,011 ms retrieval budget, so removing it saves nothing worth
having. Lexical matching is the plausible failure mode for exact policy numbers,
defined terms, and rare proper nouns — none of which this eval set probes, since
every question is deliberately paraphrased. That is a reason to keep a cheap
component whose benefit this benchmark cannot see; it is not evidence that the
component works.

## ADR-2 — Reciprocal Rank Fusion (k = 60)

**Decision.** Fuse the two ranked lists with RRF, `score = Σ 1/(k + rank)`, k=60.

**Alternatives.** Weighted score combination (requires normalising two different
score scales); learned fusion.

**Rationale.** RRF is scale-agnostic — it consumes ranks, not scores, so no
per-retriever normalisation is needed. k=60 is the standard constant from Cormack
et al. (2009). Learned fusion was not justified at this corpus size and would need
far more labelled data than the eval set holds.

**Consequence that bit us.** RRF's output is bounded by `2/(k+1) ≈ 0.033`, an
entirely different scale from every other stage. See ADR-11.

## ADR-3 — Cross-encoder scores passed through a sigmoid

**Decision.** Map the ms-marco cross-encoder's raw logit (≈ −10…+10) into `[0,1]`
with a sigmoid before it reaches the gate or UI.

**Rationale.** The raw logit is unbounded; a fixed threshold on it is meaningless,
and the UI needs an interpretable 0–100% number.

**What this is not.** A *calibrated probability*. The sigmoid is a monotone
rescaling — a 0.7 does not mean "relevant 70% of the time". Genuine calibration
would require Platt scaling or isotonic regression fitted on held-out labels and
validated with a reliability diagram plus ECE/Brier scores; none of that is done
here. Earlier revisions of this document and the code called it "calibrated",
which was wrong. The term is now "rescaled" everywhere.

## ADR-4 — Evaluation: document-level ground truth + hand-written, paraphrased questions

**Decision.** The primary eval set is authored by hand in natural user language
(`data/eval/handwritten_questions.jsonl`), paraphrased so questions do **not**
reuse the source policy's wording. Ground truth is the *source document(s)*; at
build time each is expanded to all its chunk_ids.

**Alternatives.** The auto-generated set (`build_eval_set.py`) writes a question
*from* each chunk, labelling that positional chunk.

**Rationale.** The auto set has two problems it openly admits: questions share
vocabulary with their source (flattering BM25), and the label is a positional
chunk a human can't reliably assign. Document-level labels are something a human
*can* assign ("this policy answers it"), and paraphrasing removes the
lexical-overlap bias. Both sets are kept; the hand-written one is the headline.

**Sample size.** 36 in-scope and 40 out-of-scope questions. The out-of-scope side
was 6 probes, which is not enough to support a percentage — a rate over 6
observations has a 95% interval spanning most of the range. It was expanded to 40,
including deliberate near-misses (other institutions' policies, external
legislation, live operational facts, plausibly-worded but non-existent York
policies, and prompt-injection probes) rather than only obvious off-topic
questions. It is still small; every rate is reported with `n` and an interval.

## ADR-5 — Failure-mode analysis before optimisation

**Decision.** Before changing anything, classify every eval query into one
mechanically-defined bucket (`success` / `false_refusal` / `rerank_demotion` /
`retrieval_miss`).

**Rationale.** It answers "when we're wrong, *why*?" — the question that decides
what to fix. It is what pointed at the gate and the reranker rather than at
retrieval, and later at chunking (ADR-10).

## ADR-6 — Refusal gate: fixed cross-encoder threshold, with the vector signal as the measured alternative

**Decision.** Ship the fixed `confidence_threshold = 0.3` gate on cross-encoder
scores. `scripts/calibrate_gate.py` tests whether a fitted threshold beats it,
cross-validated on held-out folds.

**What changed, twice.**

1. An earlier revision claimed a "calibrated gate" as a contribution. That was
   threshold *fitting*, not calibration (ADR-3), and the fitted threshold
   degenerated to τ ≈ 0.001 on every fold — "always answer". A threshold that low
   is not a tuned gate; it is the optimiser reporting no separating power.
   `calibrate_gate.py` now detects and reports that degeneracy explicitly.
2. **After the chunking fix (ADR-10) the degeneracy went away.** Re-fitting on the
   rebuilt index selects meaningful thresholds on every fold. The degeneracy was a
   *symptom of the truncation bug*: the cross-encoder had been scoring the first
   ~35% of each chunk, so its scores carried almost no signal, and the optimiser
   correctly concluded there was nothing to threshold on.

**What the re-run actually says** (6-fold CV, held-out; n=36 in-scope, 40
out-of-scope):

| Gate | In-scope answer | Out-of-scope refusal | Youden J |
|---|---:|---:|---:|
| cross-encoder @ 0.3 (baseline, shipped) | 50% | 70% | 0.200 |
| cross-encoder, fitted τ | 56% | 49% | 0.048 |
| **vector similarity, fitted τ** | 53% | 75% | **0.282** |
| CE OR vector, fitted τ | 53% | 73% | 0.258 |

Fitting the *cross-encoder* threshold is still worse than leaving it at 0.3
(J 0.048 vs 0.200) — it buys 6 points of in-scope answering for 21 points of
out-of-scope refusal. The **vector similarity** signal is the one that beats the
baseline on both axes, which is consistent with the failure analysis: the vector
retriever is what holds up under paraphrase. That is a lead, not a shipped change
— the intervals are wide and switching the gate's signal warrants its own
evaluation.

**Tradeoff, made explicit.** Answering more in-scope questions generally lowers
out-of-scope refusal. Where to sit on that curve is a cost decision (on policy
questions a false answer is worse than a false refusal), which is why the
threshold is a setting.

## ADR-7 — Adaptive reranking: the negative result was an artefact, and it reversed

**Decision.** Default **off**. The adaptive path (keep RRF order unless the
cross-encoder is confident) and the skip-on-agreement path both exist behind
settings flags.

**Hypothesis.** The cross-encoder is the dominant retrieval cost
(`data/eval/latency_report.md`), so skipping it when the retrievers already agree
should cut latency without losing recall.

**What the measurement said — before the chunking fix.** Deleting the
cross-encoder entirely (RRF only) scored *higher* recall than both adaptive and
always-on rerank. That was written up as a negative result: the reranker was
net-negative and the adaptive policy lost to the baseline it meant to improve on.

**What the measurement says now — after the chunking fix (ADR-10).** The ordering
inverted. At k=5 over 36 in-scope questions:

| Rerank policy | Hit-rate@5 | Recall@5 | 95% CI (recall) |
|---|---:|---:|:---:|
| RRF only (skip cross-encoder) | 78% | 0.169 | [0.12, 0.22] |
| Full rerank (shipped default) | **81%** | 0.224 | [0.16, 0.29] |
| Adaptive | **81%** | 0.224 | [0.17, 0.29] |

**Conclusion.** The original negative result was an artefact of the truncation
bug: a cross-encoder scoring the first third of every chunk demotes correct
answers, and that is what the measurement was capturing. Given whole chunks, it
helps. This is the clearest illustration in the project of why a measured negative
result is only as trustworthy as the pipeline that produced it — and why every
number was regenerated rather than carried forward.

The adaptive path stays default-off because it is now *indistinguishable* from
plain reranking (identical to three decimal places here), so it adds a branch and
a flag for no measured benefit. Skip-on-agreement fires on 5% of queries.

## ADR-8 — Fully local stack (Ollama + SentenceTransformers + ChromaDB)

**Decision.** `llama3.2:3b` via Ollama, `all-MiniLM-L6-v2` embeddings,
`ms-marco-MiniLM` reranker, ChromaDB — all local, no API keys.

**Rationale.** University policy data is privacy-sensitive; local inference means
$0 cost and no data leaving the machine. The tradeoff is CPU latency (ADR-7's
motivation) and a small model, both acceptable for the target use.

**Exception.** `src/evaluation/evaluator.py` (RAGAS) is the one component that
does *not* honour this: RAGAS defaults to OpenAI for its judge LLM. It is an
optional extra, not installed by default, and is documented as such.

## ADR-9 — Scope: what is deliberately not built

An earlier revision justified these omissions with "this is a single-user local
system". That is no longer true — the shipped system has authentication, per-user
data isolation, and a multi-service deployment. The omissions below are re-stated
without that justification:

- **Load testing** — not done. Not because the system is single-user (it isn't),
  but because it has no production traffic to size against. What *is* measured is
  per-stage latency (`data/eval/latency_report.md`) and a hard concurrency cap on
  the shared model instances. Honest status: **deferred, not justified away.**
- **Prometheus / Grafana / OpenTelemetry** — deferred. Structured JSON logs exist;
  a metrics pipeline is warranted when there is an operator to page.
- **Multi-tier caches (Redis, etc.)** — no measured need at this corpus size. Note
  that the in-memory rate limiter has the same single-instance limitation and
  would need Redis before running more than one web replica.
- **More retrieval algorithms (ColBERT, HyDE, multi-query…)** — a new technique is
  worth adding when it answers a specific measured question. Given ADR-7's
  negative result, the open question is whether the *existing* reranker earns its
  place at all, which is the cheaper thing to settle first.

## ADR-13 — Revocable sessions on top of JWT

**Decision.** Pair every JWT with a `Session` row and check it on each request.

**The constraint.** The Credentials provider forces `session.strategy = "jwt"`, so
Auth.js will not use database sessions on its own: the cookie is self-contained
and nothing server-side is consulted. The `Session` model existed in the schema
and was never written to — a table that looked like security and wasn't.

**Alternatives.** A revocation *epoch* per user (one timestamp; invalidates all of
a user's sessions at once) is cheaper — no per-session row, no per-request lookup.
It cannot express "sign out that one device", which is the common case.

**Rationale.** Sign-in mints a row and stamps its id into the token as `sid`; the
`session` callback verifies the row exists, has not expired, and belongs to the
claimed user. Failing that check omits `session.user.id`, which every route
already treats as unauthenticated — so revocation needed no changes to the
authorization checks themselves. Sign-out deletes the row; "sign out everywhere"
deletes all of the user's.

**Cost, stated plainly.** One indexed lookup per authenticated request. That is
the price of revocability with stateless tokens. It is a real cost and the reason
the check loads two columns rather than the user record.

## ADR-14 — Component decisions are paired tests with a cost rule, not interval comparisons

**Decision.** Whether a component ships is decided by
`scripts/decide_components.py`: a paired McNemar exact test on the queries where
toggling the component changes the outcome, combined with its measured latency.

**What was wrong with the previous approach.** Reporting two marginal rates and
observing that their intervals overlap cannot conclude anything — at n=36, two 78%
rates *always* overlap. Every "retained behind a flag pending further evaluation"
in earlier revisions was that non-conclusion in disguise, and it let an expensive
component stay indefinitely without ever justifying itself.

**Rationale.** The comparison is naturally paired (same queries, one component
toggled), and McNemar's test uses only the discordant pairs — far more powerful
than comparing marginals. The decision rule then puts the burden of proof on the
expensive component: not-significant plus expensive means **remove**;
not-significant plus free means keep, because removing it buys nothing.

## ADR-10 — Chunk length is denominated in the embedding model's own tokenizer

**Decision.** Size chunks with `AutoTokenizer` for the embedding model
(`all-MiniLM-L6-v2`), at 200 WordPiece tokens with 40 overlap.

**What was wrong.** Chunks were sized at 1000 tokens of `cl100k_base` — OpenAI's
BPE tokenizer, which no model in this system uses. The embedder truncates at 256
WordPiece tokens and the corpus's median chunk was far above that, so the majority
of every chunk was silently discarded before embedding and could never be
retrieved. The bug was invisible: no error, no warning, just a quietly degraded
index and a cross-encoder scoring truncated text.

**Consequences.** `tiktoken` was dropped entirely. `Settings` now refuses to
construct if `chunk_size` exceeds the embedder's usable context, so this class of
mismatch fails loudly at startup instead of silently at index time. Every number
measured before this change is void — the corpus was re-ingested and every
benchmark re-run.

## ADR-11 — Retrieval scores are typed, not bare floats

**Decision.** Every pipeline stage returns `ScoredChunk` carrying a `ScoreType`
(`BM25` / `COSINE` / `RRF` / `CROSS_ENCODER`). The refusal gate maps score type to
threshold; there is exactly one place that does so.

**What was wrong.** A single `float` in a `(text, metadata, score)` tuple carried
four incompatible units. The refusal gate compared whatever it received against
`0.3`, which is meaningful for a cross-encoder score in `[0,1]` and meaningless
for an RRF score whose *maximum* is `0.033`. The effect: both opt-in paths from
ADR-7 refused **100% of queries** whenever they were enabled — the RRF fallback
could never clear the gate. Nothing crashed and no test caught it, because the
type system saw a float either way.

**Rationale.** The unit belongs in the type. `tests/test_gate_score_types.py`
pins the specific failure: the best attainable RRF score must not be refused.

## ADR-12 — BM25 via a persisted inverted index

**Decision.** `bm25s` with the index persisted to disk, replacing `rank_bm25`.

**What was wrong.** `rank_bm25` has no on-disk format, so every process start
re-tokenised the entire corpus, and every query built a dense score array over all
N documents. Both costs scale with corpus size for no reason — an inverted index
with posting lists is the standard answer.

**Consequence.** The index is a directory, not a `.pkl` file (which was in fact
JSON — the extension was wrong too).

</details>
