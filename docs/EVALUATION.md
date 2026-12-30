# Evaluating the local snapshot

Keep existing `data/eval` files as historical evidence. The manual JSONL supplies source filenames and acceptable alternatives. Its old compiled IDs belong to a different chunker. A document hit means any chunk in an acceptable file. It cannot establish that the selected passage addresses a claim or includes all qualifications.

## Reproduce a manual run

From the root of a disposable checkout with dependencies and model weights installed, run

```sh
python -m scripts.ingest
python -m scripts.build_handwritten_eval
python -m scripts.ablation
python -m scripts.error_analysis
python -m scripts.calibrate_gate
python -m scripts.latency_benchmark
python -m scripts.decide_components
python -m scripts.eval_set_stats
python -m scripts.plot_benchmarks
python -m remediation.measure
```

Inspect `runs/v2/`. The compiler maps filename alternatives to the active snapshot's complete chunk sets. Every scorer checks schema, snapshot, distinct item IDs, accepted documents and exact gold IDs. Negatives intentionally have no accepted documents or chunks. Old IDs cannot be repaired by deleting unmatched labels. The ablation defaults to 40 candidates per retriever for k up to 10, while k=5 diagnostics default to 20. The paired measurement runs both depths over the same warm stores. Runtime NN ties, floating point and generated output can vary.

`bash scripts/build_combined_eval.sh` compiles separate manual, generated and combined inputs. `bash scripts/finalize_eval.sh --k 5` also runs both report suites in separate directories. Make a new output directory for a new experimental configuration. The cache digest includes data, settings without the shared secret, code, installed model packages, pinned revisions, active generation and fold assignment. Costs require matched timings for all positives. A subset timed with --n cannot supply costs for a full comparison.

## Review before drawing conclusions

The historical pool contains 76 manual and 172 generated items. Four conflicting duplicate rows are quarantined together. Review JSON preserves candidates for inspection, including exact quotes and offsets where supplied. Older generated items lack saved spans. Verify acceptable alternatives without discarding minority labels. The retained 244 combined rows remain a development set. Grouping uses shared documents, normalized versions, explicit family metadata, related subjects and question-word similarity. It can miss paraphrases. Candidate grids use training folds only.

Commission independent reviewers to select genuinely unseen families before collecting new questions. Have a policy owner confirm the operative version, scope, alternative authorities, passages, required clauses, exceptions and deadlines. Lock the split and adjudication before running a release comparison. Exclude these development examples from the holdout. Report family-level counts, discordant pairs, uncertainty and disagreements.

Report document hit, passage sufficiency, gate acceptance, final refusal on each class, clarification, generation correctness, missing qualifications, source location, support and final UI state separately. The [engineering comparison](../remediation/BEFORE_AFTER.md) and [historical abstention review](../remediation/ABSTENTION.md) show why one percentage cannot describe these outcomes.
