# Gate Threshold Fitting & Adaptive Reranking

Cross-validated (6-fold, stratified) over the hand-written eval set (n=76: 36 in-scope, 40 out-of-scope). Every non-baseline number is measured on the **held-out** fold, so thresholds are never scored on the data that chose them.

> This fits a decision **threshold**. It is not probability calibration: the cross-encoder score is a sigmoid-rescaled ranking logit, not a calibrated probability, and no reliability diagram / ECE / Brier score is computed here.

## Experiment A — Refusal gate

| Gate | In-scope answer rate | Out-of-scope refusal | Balanced acc. | Youden J |
|------|---------------------:|---------------------:|--------------:|---------:|
| cross-encoder @ 0.3 (baseline) | 50% | 70% | 60% | 0.200 |
| cross-encoder, fitted τ | 56% | 49% | 52% | 0.048 |
| vector similarity, fitted τ | 53% | 75% | 64% | 0.282 |
| CE OR vector (fitted τ) | 53% | 73% | 63% | 0.258 |

Baseline 95% CIs — in-scope answer rate [34%, 66%] (n=36); out-of-scope refusal [55%, 82%] (n=40).

**Result:** the best held-out gate (*vector similarity, fitted τ*) moves the in-scope answer rate 50% → 53% (+3 pts), and out-of-scope refusal 70% → 75% (+5 pts). Where to sit on that curve is a cost decision (false answer vs false refusal).

**Caveat:** only 40 out-of-scope probes, so the refusal-rate column is coarse — each CV fold sees ~6. The 36-question in-scope side is the more reliable half, and even it has intervals tens of points wide.

## Experiment B — Adaptive reranking

Recall / hit-rate at k=5 over 36 in-scope questions. CIs are percentile bootstrap over queries.

| Rerank policy | Recall@k | 95% CI | Hit-rate@k |
|---------------|---------:|:------:|-----------:|
| RRF only (skip cross-encoder) | 0.169 | [12%, 22%] | 78% |
| Full rerank (current pipeline) | 0.224 | [16%, 29%] | 81% |
| Adaptive (trust CE only when confident) | 0.224 | [17%, 29%] | 81% |

**Result:** `full_rerank` scores highest (recall 0.224). The confidence intervals overlap, so treat the ordering as suggestive rather than established at this sample size.

Separately, the cross-encoder could be skipped entirely on 4/76 (5%) queries where BM25 and vector already agree on the top document — a latency saving with no reranking cost on those queries.

---
_Reproduce: `python -m scripts.calibrate_gate --k 5 --folds 6`. Signals and orders are cached in `data/eval/calibration_cache.json`._