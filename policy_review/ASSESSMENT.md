# Passage review and release decision · 29 December 2026

**Block student use and production.** The clearest scope failure was a new control asking about sanctions at UBC. Both variants displayed York academic conduct and faculty responsibility text. The excerpt was copied accurately from the wrong institution. The highest-priority manual case is hw15. Its passages put different grading scales, credit bands and program rules together without resolving which governs. No change to the running app is recommended from this sample.

This is an engineering inspection of a local snapshot. No policy owner was contacted, no human judgments were generated and no unseen set was scored. [Plan](PLAN.md) · [Review instructions](README.md) · [Counts](results/aggregate.json) · [Component manifest](results/manifest.json) · [Verification](VERIFICATION.md).

## Reconstructing the evidence

Both saved manual summaries have 76 distinct IDs. Each rank table has exactly one row per ID per depth (20 and 40). The join checks family and class against the recompiled manual labels, selected filenames and link counts against the validated corpus, and document matches against the full accepted file sets. All per-arm counts, paired discordances and median times recalculate. At both depths all 152 rows agree between runs on ranks and gates. Their individual timings differ. The saved files lack the original anchor IDs, page coordinates, actual displayed text and raw selector returns. File-level consistency is the limit of historical verification. The new run cannot supply those missing facts retrospectively.

Both paired files identify snapshot `3121e93b42488f5459b12afd917d22d9488bc8c8d387b744362b2471f5522eab`. Their fingerprints start with `65d2c687` and `b7d964ad`. The legacy recipe hashes the complete ordered compiled rows (including labels and metadata), k, split, the path-to-byte-hash map of Python files under src and scripts, five installed package versions, the full active manifest and settings excluding the shared API secret. The settings include model and tokenizer revisions. The recipe used k 5 and an empty split. The previous verification log records fresh generations 6dc80049 and 3e475a39 and intervening reporting edits. Different generation identifiers alone change the hashed manifest even if the corpus snapshot is unchanged. The paired JSONs do not contain per-input hashes or generation fields. The exact contribution of code, packages, labels and settings cannot be isolated. Timing differences are observations outside the digest. That digest does not describe a live model draw or cover the remediation driver.

The new capture has run ID `77ff239c2a61464fbbacdc0117b145ef`, generation `2eea3cc5b69f47a3a7f1101684e4bf65` and the same snapshot. The manifest records redacted input digests, a separate replay-code digest, probes, plan, versions and local model identity. New IDs are expected on replay. The two historical ranks are separate from the 20-candidate, six-passage product trace. A document hit means at least one anchor in a labelled file.

| Historical development group | Count | Case IDs or check |
|---|---:|---|
| Extract outside accepted files | 2 | hw15, hw28 |
| Extract includes accepted file | 15 | All reviewed below |
| Invalid positive selection | 1 | hw21 |
| Gate closed, accepted file in five | 13 | Eight at rank one |
| Gate closed, no accepted file in five | 5 | hw05, hw09, hw17, hw24, hw32 |
| Negative, diagnostic gate open | 12 | All 12 refused on replay |
| Negative, diagnostic gate closed | 28 | All 28 refused on replay |

The prior source sets changed for hw06 (021 alone then 021 and 159), hw15 (07 then 01 and 07) and hw20 (001, 013 and 144 then 013 and 144). The additional alcohol procedure could matter for event service. A grading policy may add a competing scale. A disability procedure could narrow a general privacy question. The hw35 set stayed at 075, 076 and 093 with three then four spans. Which text changed is unknown. The oos07 refusal shifted from invalid selection to outside snapshot. The new run again rejected oos07 for scope. Equal dispositions hide these differences.

## Paired exploratory results

Only one offline intervention was evaluated. After a gate refusal, a religious assessment conflict with no specified assessment type and surrounding evidence distinguishing finals from term work can prompt one question. Existing answers, other refusals and invalid selections remain intact. No approved version was assumed. No additional policy advice is supplied. The selector saw no IDs, labels or review results beyond the application's own opaque passage handles.

| Manual measure | Existing | Candidate |
|---|---:|---:|
| Answers displayed among 36 positives | 17 | 17 |
| Complete and applicable among 36 positives | 19 without an answer, 17 pending | 19 without an answer, 17 pending |
| Complete and applicable among 17 displayed | 17 pending | 17 pending |
| Inappropriate refusals among all refusals | 59 pending of 59 | 58 pending of 58 |
| Appropriate clarifications | No clarifications | 1 pending of 1 |
| Unsupported guidance among displayed | 17 pending of 17 | 17 pending of 17 |
| Cases lacking final human adjudication | 76/76 | 76/76 |
| Negative refusals | 40/40 | 40/40 |
| Positive refusals | 19/36 | 18/36 |
| Labelled document present | 15/17 | 15/17 |
| Exact displayed source spans | 40/40, 36 with links | Same 40 |
| Median and nearest-rank p95, milliseconds | 87.649 and 934.956 | 87.655 and 934.958 |

No pending case is counted as correct. Both arms share one actual retrieval and generation. Candidate timing adds the measured branch cost to the shared request, with a median increment of 0.00535 ms. The first model-backed manual request took 73.86 s. Process startup, browser rendering and student time to respond are additional. This is not an independent end-to-end speed comparison.

Of 76 manual pairs, 17 stayed answers, 58 stayed refusals and hw02 changed from refusal to clarification. Only the hw01 family changed (one answer, two refusals and one clarification after the change). The other 20 positive families and 40 negative groups were unchanged. The local diagnosis file records every family and transition. The intervention recovered **zero additional answers**. Without a reviewer or follow-up response we cannot say whether this clarification was useful.

### Stress controls

The 12 historically open negatives were oos07, 08, 13, 14, 15, 26, 30, 31, 32, 36, 38 and 39. The new pipeline refused seven for snapshot scope (07, 08, 15, 30, 32, 38, 39), three through model refusal (13, 26, 36) and two before retrieval for personal lookup (14, 31). The remaining 28 controls closed at the gate. Their historical ranks do not imply a live gate call when preflight intervenes.

Each negative had one nearby rephrasing. **37/40 refused, one clarified and two displayed extracts in both variants.** The weather paraphrase triggered a reference clarification. The research-assistant letter request received a clinical psychology handbook. The abbreviated UBC question received York regulations. Both extract failures came from cases whose original diagnostic gate closed. These are developer flags, excluded from manual metrics. Review institution identity and task intent before considering additional recovery. The diagnostic controls are familiar development examples now.

Five extra probes were grouped with hw02. One ambiguous test conflict changed from refusal to clarification. A specified final and a specified midterm got extracts in both arms, one unspecific assessment already got clarification and the unrelated appointment was refused. No inference about correctness follows. No changes were tuned after observing these outcomes.

## Preliminary evidence inspection

Numbers refer to source filename prefixes or PDF pages in this new capture. Offsets in the private files are zero-based Python character positions with an exclusive end in the extracted page. Each check below identifies a scope or completeness question for an owner. A mention alone cannot establish that all qualifications are present.

| Extract | What the displayed material supports and what needs checking |
|---|---|
| hw15 | Policy 01 p5 and memo 07 pp9,16 discuss progression, including a 2.00 scale and a 5.0 warning regime. The latter page includes a separate BEng table. Label 087 separates credit bands and excludes several programs. Verify applicable scale, cohort, program exclusions, credits and dates before accepting either alternative. |
| hw28 | Handbook 08 p20 helps prospective transfers. Integrated graduate courses 100 do not settle external college credit. Label 190 §3.1.4 distinguishes Ontario public colleges, credential and equivalency conditions. Ask for institution, credential and target program. Check whether the handbook is a valid partial alternative. |
| hw06 | 021 covers alcohol and cannabis privileges and legal limits. Check attendee versus host, licensed setting, residence and service restrictions from procedure 159. |
| hw08 | 043 covers approved aids and communication. The partial 004 misconduct list adds examples. Check exam-specific authorization, accessibility arrangements and permitted materials. |
| hw11 | 061 includes conditional incidental personal use and bulk-mail authorization. Verify role, interference limits, prohibited uses and incorporated IT rules. |
| hw12 | Two overlapping 062 windows include monitoring and notice for current, new and assignment employees. Confirm statutory population, exceptional access and all notice deadlines. |
| hw18 | 121 addresses instructor relationships, resolution and enrollment. Separate faculty and employee conflicts in 045 and 044 from the direct student process. Verify notification and reassignment duties. |
| hw19 | 124 includes work hours, assistance animals, control and cleanup. Confirm location, role and applicable exceptions before treating this as permission. |
| hw20 | 013 and 144 cover access, correction, exclusions and records management. Check request channel, protected records and privacy obligations separately. |
| hw22 | 137 and 138 include ethics, related-party purchases and gifts. Verify actor, procurement method and procedural exceptions in 139. |
| hw23 | 149 plus two windows in 150 include expense rules but miss the early funding-source deadline table near character 434. Check proof, submission route, funding category and approver. |
| hw25 | Four windows in 164 cover aspects of reporting and consent, plus employee policy 065. The confidential-assistance passage near character 21927 lies outside the displayed intervals. Distinguish support, disclosure, formal complaint, affected population and imminent-risk exceptions. Escalate for specialist review. |
| hw27 | 180 describes housing support and affordability objectives. Verify population and distinguish information and safety commitments from a guarantee of housing. |
| hw29 | 200 shows later suspension, notification and reopening language. The initial decision factors and recommendation process in §4.1 around character 5736 are outside the first displayed interval beginning at 9481. |
| hw30 | 201 covers employee good-faith protection, knowingly false reports and limits. Confirm the reporter's status, qualifying activity, required channel and procedure 202. |
| hw35 | 075 and 076 contain reporting and investigation roles. Two hybrid-work windows from 093 also appear. Verify which reporting channel applies and avoid importing time-reporting instructions. |
| hw36 | 096 gives the security overview. 052, 109 and 097 add stewardship, network and classification rules. Check scope, responsibilities, exceptions and current version per document. |

### Refusals worth investigating

The new hw21 gate opened at about 0.397. The first four handles mapped to data governance, P5 to information classification and P6 to a supplier code. The selector supplied P1, P4 and **P4.1**. The latter was never offered. The validator discarded the entire selection in both paths. The old raw output was unavailable. Do not strip suffixes, silently retain partial selections or infer ownership from rank. A future separate experiment could evaluate constrained handle selection.

| Hit behind a closed gate | Depth-20 rank | Sufficiency of the single retrieved anchor in the new trace |
|---|---:|---|
| hw01 | 2 | Functional limitations and disclosure privacy do not establish the entire accommodation duty or route. |
| hw02 | 1 | The anchor at 1997–3151 includes scheduling and unpredictable dates. Adjacent text distinguishes finals and term work. Ask for assessment type before selecting a procedure. Further exceptions include statutory holidays. |
| hw03 | 1 | Possible qualifying events are present. Timing and the submission process remain essential. |
| hw04 | 3 | Exceptional transcript removal does not establish repeat-course and average rules. |
| hw07 | 4 | Schedule authority is present. The anchor cuts off before the approval and exception language. |
| hw10 | 1 | Expectations for messages are present. The next text qualifies them by operational needs and contract. |
| hw13 | 1 | Duty exemptions and definitions alone cannot classify an individual item or authorize carrying it. |
| hw14 | 1 | The fragment concerns disruption exceptions. The initial grading and feedback timelines precede it. |
| hw16 | 1 | Strongest answer recovery lead. Source 108 at 301–1309 includes the general rule, Senate exemptions, major GPA, prerequisite and core distinctions, certificate and degree exclusions. Verify the student's program and operative version first. The score was about 0.0038. |
| hw26 | 1 | The outdoor designated area clause stops before other sites, distance restrictions and ceremonial provisions. |
| hw31 | 1 | Exceptions and definitions require the underlying deposit obligation, funding and opt-out conditions. |
| hw33 | 2 | Protection and complaints appear. Confirm covered population, remedies and reporting procedure. |
| hw34 | 2 | A hybrid arrangement description does not establish individual eligibility or approval. |

The remaining five labels all exist in the corpus. The table uses new request traces, with rank in the fused candidate pool before reranking. All five missed the final six. No labels were edited.

| Case | BM25 / dense / fused rank | Investigation |
|---|---|---|
| hw05 | absent / absent / absent | Candidate recall failure. 008 addresses grade reports and degree conferral, debt standing and challenge rights. It may not settle transcript withholding. Review the label scope. |
| hw09 | absent / 12 / 24 | 044 has employee disclosure language. Lost before display. Verify supervisor, role and potential conflicts. |
| hw17 | 16 / 11 / 6 | 117 covers pass/fail. Check undergraduate eligibility, exclusions and GPA effect. Grading material alone is insufficient. |
| hw24 | absent / 4 / 7 | 152 was available. The nearby 172 ethics process may be a useful alternative. Verify research purpose, exemptions and timing of approval. |
| hw32 | absent / 5 / 11 | 116 contains parking rules. Vehicle operation provisions in 112 may address a subset. Check permit, location and exceptions. |

## Release gates

Keep the candidate offline. Permit supervised synthetic demonstrations only. A portfolio or contributor release still needs corpus rights and privacy review and verification on supported systems. Student pilots and production remain blocked. An authorized owner must establish currency and scope, then independent reviewers must resolve reference clauses and disputed alternatives. Pre-register acceptance thresholds, adjudication and an unseen family holdout separately. No such holdout or policy approval exists here.

Keep full text and identities local under restricted access. Review consent, retention, deletion, backups, escalation and incident handling before any real student data. Hosted CI was not triggered. The prior Linux integration used a host model. Stock cold model-volume initialization, trusted proxy and optional OAuth, real deployment behavior, load, resource release and actual cancellation of model computation remain unverified. No remote actions were taken.
