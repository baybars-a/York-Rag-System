# Engineering comparison

Baseline 8d5f5b0 on main. See [verification](VERIFICATION.md) for command scope and [the tracker](STATUS.md) for findings. A journey pass refers to the tested scenario only.

## Critical journeys

| # | Journey | Audit | Local retest | Evidence and limits |
|---|---|---|---|---|
| 1 | Guest start | PASS | PASS | Built Chromium at 360 px reached sign-in and composer. Session returned 200. |
| 2 | Dog on campus | FAIL | PASS | Live model and browser returned work-hours caution and working-animal distinction. Original snapshot verified. |
| 3 | Disability and religious rescheduling | FAIL | PASS | Asked for assessment type and applicable conflict. Separate final and midterm controls retain the initial contact, conditional escalation and non-final exception. No individualized ruling. |
| 4 | Ambiguous appeal | FAIL | PASS | Browser asked for the decision and steps. No invented deadline. |
| 5 | Unrelated weather | PASS | PASS | Exact refusal after Stop and restart. Empty sources. |
| 6 | Grade deadline follow-up | FAIL | PASS | After a real grade turn the browser requested procedure, stage and term. No unscoped history is sent to the model. |
| 7 | Citation | FAIL | PASS locally | Expanded passage matched the displayed extract. The York URL matched the corpus header and successful scrape record. Live site availability and policy currency unverified. |
| 8 | Guest reset | PASS | PASS | New question cleared displayed text. No carryover into new submissions. |
| 9 | Owner returns | BLOCKED | PASS | Production credential registration, login, save, page reload and history selection restored exact text. Repeated with eight controlled outcomes. |
| 10 | Delete active thread | BLOCKED | PASS | Injected DELETE 500 retained active state. Real retry removed the thread. Fresh list was empty. |
| 11 | Model offline | PASS | PASS | Health reported model unavailable. Search 200, chat 200 with one typed error after headers. Browser stopped with an unavailable message. |
| 12 | Missing index | FAIL | PASS | Missing live BM25 file returned 503 for health, search and chat in TestClient. Empty directory on real boot gave matching 503 and a terminal browser error. |
| 13 | Changed and removed documents | FAIL | PASS | Real temporary BM25 and Chroma stores stayed paired at 2/2, 2/2, 2/2 and 1/1. Both retrievers returned only current text. Rename, rollback and failure tests included. |
| 14 | Zero candidates | PASS | PASS controlled | Real API and built browser with deliberately empty retrieval produced refusal and no source. Model skipped. This remains a fault-injection test. |
| 15 | Stop and disconnect | FAIL | PASS for UI and transport | Real Stop followed by accepted question. Controlled early and late stops closed both HTTP streams. Reset and EOF ended locally without stale text. GPU work termination is unverified. |
| 16 | Restart | PASS | PASS locally | Relaunched Python API loaded the same index and served the weather turn. Linux Compose also reused the exact generation and answered again with a separately hosted model. |

The baseline had six passes, eight failures and two blocked journeys. The local repeat met all 16 scoped expectations, including the deliberately controlled empty retrieval. This is a regression result. It does not estimate accuracy for new questions.

## Retrieval and accepted documents

The audit found 0/508 old manual gold IDs in the then-current Windows index. Reconstructing the previous Windows path convention matched 508/508. Span-v2 records use stable relative source, content revision, page, occurrence and original offsets. Corpus size remained 216 files and 2,864 chunks. The same tokenizer and overlap operate on a corpus with no repeated-page collision observed at full scale. Preserving original text and fixing page identity did not require padding or pruning the index. Do not compare chunk keys across formats.

The audit's repaired-label **16/36** measured a document hit and an open gate. The same 16/36 occurred at depth 20. The historical manual 1/7 and 12/21 came from deliberately challenging cases. None of these ratios measure population answer accuracy.

All rows below share the same 36 positives, 40 negatives and top-five cutoff within one warm, paired run. “Miss open” means gate open without a labeled document among five. It is an exposure measure. It does not count incorrect generated answers. Dense uses its standalone 0.3 score gate. Fusion uses the experimental cosine test at 0.45. The default cross-encoder gate is 0.3. The adaptive arm trusts the reranked order at 0.5 or above and uses fusion otherwise.

| Candidates per retriever | Order | Document hit /36 | Hit and gate open /36 | Positive closed /36 | Negative open /40 | Miss open /36 |
|---|---|---:|---:|---:|---:|---:|
| 20 | Dense | 28 | 28 | 0 | 33 | 8 |
| 20 | Fusion | 28 | 20 | 11 | 14 | 5 |
| 20 | Cross-encoder | 29 | 16 | 18 | 12 | 2 |
| 20 | Adaptive | 27 | 20 | 10 | 16 | 6 |
| 40 | Dense | 28 | 28 | 0 | 33 | 8 |
| 40 | Fusion | 28 | 21 | 9 | 15 | 6 |
| 40 | Cross-encoder | 28 | 15 | 18 | 12 | 3 |
| 40 | Adaptive | 27 | 20 | 9 | 16 | 7 |

The prior adaptive gate accepted 36/36 positives and 40/40 negatives at depth 20. Removing the rank-only fallback closed 24 additional negatives and ten positives. Six positive gate openings still missed the accepted document. Leave this alternative off. The default gate closed on 18 positives, including 13 document hits. Of seven document misses, one was absent from the pool, five were outside both top-five lists, and only hw28 fell from within the fused top five (rank 3) to outside the reranked five.

At depth 20, reranking gained two hits and lost one against fusion. The difference was +2.8 percentage points with a paired query-bootstrap 95% interval of −6 to +11 points. At depth 40 gains and losses were two each. Dense versus fusion split four gains and four losses at both depths. Two-sided exact McNemar p = 1 for these document-hit comparisons. Related questions can reduce effective sample size. The paired evidence is too weak to establish superiority. A separate warm, matched depth-20 run over 36 positives averaged 64.55 ms reranking out of 74.99 ms total. A cost-only proposal to drop the reranker cannot resolve what would replace its gate.

See [per-question ranks and gate decisions](ranking.csv), [paired counts](paired.json) and [family results](families.csv). The family table covers 21 positive groups and 40 negative groups. It records depth-20 ranks alongside the final model run. The ranking measurements and model calls are separate observations.

## Generation, source support and abstention

The [historical check](ABSTENTION.md) recovered the two 248-row sibling artifacts. The new 76-item runs use only the unchanged manual questions. They have different index identity, model behavior and scope. The engineering replays informed the repair. None is a fresh holdout.

| Local iteration | Answerable extracts | Answerable refused | Negative extracts | Negative refused | Clarifications | Extracts containing a labeled file |
|---|---:|---:|---:|---:|---:|---:|
| Structured selection and surrounding text | 17/36 | 19/36 | 8/40 | 32/40 | 0/76 | 15/17 positives |
| Added static-snapshot scope checks | 17/36 | 19/36 | 1/40 | 39/40 | 0/76 | 15/17 positives |
| Added personal-data check before retrieval | 17/36 | 19/36 | 0/40 | 40/40 | 0/76 | 15/17 positives |

The first replay displayed eight unsupported-by-label extracts on negatives. The second produced an unrelated academic-integrity policy for a personal-address lookup. The final run refused both directory lookups before retrieval. Other negatives were closed by the gate (28), scope checks (7), model refusal (2) or invalid selection (1). Scope checks are heuristics. A new phrasing can evade them or trigger unnecessary refusal. Random model variation confounds differences between runs.

Across the final 36 positives, 18 were gated out and one selection was invalid. Two answers fell outside accepted files. The honours question hw15 selected a grading memo. Transfer credit hw28 selected a handbook and a graduate policy. Both have some topical overlap. Review applicability and alternative labels independently. **15/17 is only a document match.** The 41 displayed spans all matched anchor, page, offsets, snapshot and source text. Of these, 38 had matching original URLs. Exact transcription checks do not verify claim support. No independent correctness or qualification score is available. [Manual outcomes](manual.csv) preserve each iteration's decision.

## Required-clause diagnostics

[The 18-case diagnostic](diagnostics.csv) returned 11 extracts, five clarifications and two refusals. All 14 spans matched the source. Twelve had matching URL metadata. These are developer checks against the stored snapshot. No new legal or policy determinations were made.

| Cases | Preliminary review against stored text |
|---|---|
| 1, 6, 11, 12, 16 | Grade policy includes academic grounds, initial course-director contact, reviewable work, possible increase, reduction or confirmation, written department request when unresolved or unavailable, term cutoffs and later minimum, exceptions and distinct procedural appeal stages. Case 11 also selected a separate disruption document whose applicability is unverified. |
| 2, 4, 5 | Asked for procedure and term, assessment type and accommodation, or decision and prior steps. No action or deadline supplied before clarification. |
| 3, 14 | Dog case included working animals, work hours, supervision and control. A work-hours paraphrase returned an extract in the earlier run and a model refusal on repeat. This is a reproducible reason to keep usefulness under review. |
| 7, 8 | Pass/fail response mixed the relevant policy with a disruption passage. Verify eligibility and GPA scope. Weather was refused. |
| 9, 10 | Future guarantees and conflicting rules originally returned extracts. The next run requested scope and applicability instead. |
| 13, 15 | The religion policy preserves the final-exam agreement, course director and initial 21-day step before the December or April period. The 14-day escalation has conditions. Nonfinal work has a separate rule and an early-term exception. Both passages include the distinctions. The reader must identify which section applies. |
| 17, 18 | Alcohol procedures and employee conflict disclosures were surfaced. The latter also included procurement guidance. Applicability of specialist rules requires review. |

The UI now states what was retrieved and retains exact text. Long extracts can still be difficult to interpret. Withholding unvalidated model output adds the selection time before any usable text. Median buffered time was 0.755 s for warm diagnostic selections, with a cold first selection of 79.723 s. The manual replay had a 0.719 s median selection and a maximum end-to-end request of 78.464 s. These are observed durations in this environment. No matched unbuffered baseline was collected to isolate overhead.

## Measurement integrity and limitations

The 172 original generated rows contain two duplicate pairs with contradictory source labels. IDs gen0001, gen0112, gen0054 and gen0066 are held for review together. All 172 appear in [the review queue](review.csv). The original material and its missing quote details were preserved. New proposals retain exact quoted text and coordinates. Verbatim matching cannot adjudicate relevance. The generated mean lexical overlap was 0.335 versus 0.479 manual, a difference of −0.144. The samples differ in composition.

Group-aware folds are for development. No independent adjudicator or unseen family holdout was available. The 84 historical unscored positive outputs remain unscored. A source owner must resolve currency and qualifications. See [release conditions](RELEASE_READINESS.md).

## Repeat on a fresh index with the same development sample

A second disposable export rebuilt the identical snapshot (generation 3e475a395e864be6b4d1dfc62825b76d). The [paired totals](repeat/paired.json) matched both depths in the first run. The [second rank table](repeat/ranking.csv) retains that run's timings. This is a repeatability check on the same questions and local model. It supplies no new holdout evidence.

- The [76 manual outcomes](repeat/manual.csv) retained every answer/refusal status and the 15/17 accepted-file count. The model selected 43 exact spans with 39 original links, compared with 41 and 38. The file sets changed for hw06, hw15 and hw20. The honours selection added a grading policy but still missed the accepted label. The number of spans changed for hw35 as well. One negative (oos07) changed refusal reason from invalid selection to outside snapshot.
- The [18 diagnostic outcomes](repeat/diagnostics.csv) kept the same 11 answers, five clarifications and two refusals. Case 7 now returned one passage. The repeat had 13 exact spans, 12 linked. The family counts and the review queue were byte-identical.
- The repeated warm median selection times were 0.642 s manual and 0.650 s diagnostic. Startup still cost tens of seconds on the first selection. The consistency of aggregate counts concealed changes in supporting text. Adjudicate complete responses and source qualifications before using these numbers to set a release criterion.
