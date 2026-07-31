#!/usr/bin/env python3
"""
Decide whether the cross-encoder and BM25 earn their place. Output a verdict.

The ablation report shows point estimates and intervals. This script turns that
into a decision, because "78% vs 78%, intervals overlap, retained behind a flag"
is not an answer — it is a deferral, and it costs 3 seconds per query to keep
deferring.

Method
------
Both components are compared on the SAME queries, so the comparison is paired.
That matters: an unpaired comparison of two 78% rates over 36 queries has no
power at all, while a paired test asks the much sharper question "on the queries
where the two configurations *differ*, which one wins?" — the standard exact test
for that is McNemar's, on the discordant pairs only.

For each component we compute, at the chosen k:
  * paired hit-rate difference with a bootstrap CI over queries
  * McNemar's exact test on discordant queries
  * the measured latency cost from data/eval/latency_results.json
  * a decision rule that accounts for cost, not just significance

Decision rule
-------------
  KEEP     the component wins significantly (p < 0.05)
  REMOVE   the component loses significantly, OR the difference is not
           significant and the component costs meaningful latency
  KEEP     not significant and the component is ~free (nothing to gain by
           removing it, and it may help on query types this set misses)

The middle branch is the important one. A component that cannot be shown to help
and costs 98% of the retrieval budget should be removed on cost grounds; the
burden of proof is on the expensive thing.

Usage:
    python -m scripts.decide_components --k 5
    python -m scripts.decide_components --eval data/eval/qa_combined.json --k 5
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from math import comb

from dotenv import load_dotenv

from src.config.settings import settings
from src.evaluation.retrieval_metrics import hit_rate_at_k
from src.evaluation.stats_utils import bootstrap_ci
from src.utils.logger import get_logger

load_dotenv()

logger = get_logger("decide_components")

# Latency below which a component is "free" and not worth removing for cost.
FREE_MS = 25.0


def mcnemar_exact(wins_a: int, wins_b: int) -> float:
    """Two-sided exact McNemar p-value on discordant pairs.

    Under H0 each discordant pair is a fair coin, so the count follows
    Binomial(n, 0.5). Concordant pairs carry no information and are excluded —
    which is exactly why this is far more powerful than comparing two marginal
    rates.
    """
    n = wins_a + wins_b
    if n == 0:
        return 1.0
    k = min(wins_a, wins_b)
    tail = sum(comb(n, i) for i in range(k + 1)) / (2**n)
    return min(1.0, 2 * tail)


def _paired_compare(
    name: str,
    with_ids: list[list[str]],
    without_ids: list[list[str]],
    relevant: list[set[str]],
    k: int,
    cost_ms: float,
) -> dict:
    with_hits = [hit_rate_at_k(r, rel, k) for r, rel in zip(with_ids, relevant, strict=True)]
    without_hits = [
        hit_rate_at_k(r, rel, k) for r, rel in zip(without_ids, relevant, strict=True)
    ]

    only_with = sum(1 for a, b in zip(with_hits, without_hits, strict=True) if a > b)
    only_without = sum(1 for a, b in zip(with_hits, without_hits, strict=True) if b > a)
    p = mcnemar_exact(only_with, only_without)

    diffs = [a - b for a, b in zip(with_hits, without_hits, strict=True)]
    lo, hi = bootstrap_ci(diffs)
    n = len(relevant)

    significant = p < 0.05
    if significant and only_with > only_without:
        verdict, why = "KEEP", "measurably improves hit-rate"
    elif significant and only_without > only_with:
        verdict, why = "REMOVE", "measurably reduces hit-rate"
    elif cost_ms > FREE_MS:
        verdict, why = (
            "REMOVE",
            f"no measurable benefit and costs {cost_ms:.0f} ms/query",
        )
    else:
        verdict, why = (
            "KEEP",
            f"no measurable benefit but effectively free ({cost_ms:.1f} ms/query)",
        )

    return {
        "component": name,
        "n_queries": n,
        "hit_rate_with": sum(with_hits) / n,
        "hit_rate_without": sum(without_hits) / n,
        "mean_difference": sum(diffs) / n,
        "difference_ci": [round(lo, 4), round(hi, 4)],
        "helped_only_by_component": only_with,
        "hurt_only_by_component": only_without,
        "discordant": only_with + only_without,
        "mcnemar_p": round(p, 4),
        "significant_at_005": significant,
        "cost_ms_per_query": cost_ms,
        "verdict": verdict,
        "reason": why,
    }


def _ids(chunks) -> list[str]:
    return [c.chunk_id or f"_{i}" for i, c in enumerate(chunks)]


def run(eval_path: str, k: int, out_dir: str) -> None:
    with open(eval_path, encoding="utf-8") as f:
        eval_set = json.load(f)
    in_scope = [e for e in eval_set if e.get("in_scope", True)]
    if not in_scope:
        logger.error("No in-scope questions in the eval set.")
        sys.exit(1)

    latency = {}
    lat_path = os.path.join(out_dir, "latency_results.json")
    if os.path.exists(lat_path):
        with open(lat_path, encoding="utf-8") as f:
            latency = json.load(f)
    ce_cost = latency.get("cross_encoder", {}).get("avg_ms", 0.0)
    bm25_cost = latency.get("bm25", {}).get("avg_ms", 0.0)

    from src.retrieval.pipeline import RetrievalPipeline
    from src.retrieval.rrf_fusion import rrf_fusion

    pipeline = RetrievalPipeline()
    if not pipeline.bm25_index.is_ready or pipeline.vector_store.get_collection_count() == 0:
        logger.error("Index empty — run `python -m scripts.ingest` first.")
        sys.exit(1)

    deep_k = max(settings.top_k_retrieve, k * 4)
    relevant: list[set[str]] = []
    reranked, fused_only, vector_only = [], [], []

    logger.info(f"Comparing components over {len(in_scope)} in-scope questions at k={k}")
    for i, item in enumerate(in_scope, 1):
        res = pipeline.retrieve(
            item["question"],
            use_rewriting=False,
            top_k_retrieve=deep_k,
            top_k_rerank=max(k, settings.top_k_rerank),
        )
        relevant.append(set(item["relevant_chunk_ids"]))
        reranked.append(_ids(res["final_chunks"]))
        fused_only.append(_ids(res["fused_results"]))
        # Dense-only arm: fuse the vector list with an empty lexical list so the
        # ordering goes through the identical code path, isolating BM25's effect.
        vector_only.append(_ids(rrf_fusion([], res["vector_results"], k=settings.rrf_k)))
        if i % 20 == 0:
            logger.info(f"  {i}/{len(in_scope)}")

    results = [
        _paired_compare("cross_encoder", reranked, fused_only, relevant, k, ce_cost),
        _paired_compare("bm25", fused_only, vector_only, relevant, k, bm25_cost),
    ]

    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "component_decisions.json"), "w", encoding="utf-8") as f:
        json.dump({"k": k, "eval_set": eval_path, "decisions": results}, f, indent=2)

    _write_markdown(os.path.join(out_dir, "component_decisions.md"), results, k, eval_path)


def _write_markdown(path: str, results: list[dict], k: int, eval_path: str) -> None:
    lines = [
        "# Do the Components Earn Their Place?",
        "",
        f"Paired comparison at k={k} over `{os.path.basename(eval_path)}`. Each "
        "component is toggled on the *same* queries, so the test is paired: "
        "McNemar's exact test on the discordant queries, which is far more "
        "powerful than comparing two marginal rates at this sample size.",
        "",
        "| Component | With | Without | Δ | 95% CI | Discordant (help/hurt) | p | Cost | Verdict |",
        "|---|---:|---:|---:|:---:|:---:|---:|---:|:---|",
    ]
    for r in results:
        lo, hi = r["difference_ci"]
        lines.append(
            f"| `{r['component']}` | {r['hit_rate_with']:.1%} | "
            f"{r['hit_rate_without']:.1%} | {r['mean_difference']:+.1%} | "
            f"[{lo:+.2f}, {hi:+.2f}] | "
            f"{r['helped_only_by_component']}/{r['hurt_only_by_component']} | "
            f"{r['mcnemar_p']:.3f} | {r['cost_ms_per_query']:.0f} ms | "
            f"**{r['verdict']}** — {r['reason']} |"
        )
    lines += [
        "",
        "**How to read the discordant column.** `help/hurt` counts only the "
        "queries where the two configurations disagreed. Everything else is "
        "uninformative about the component. If both numbers are small, the "
        "component is barely doing anything either way, whatever the marginal "
        "rates look like.",
        "",
        "**Why a non-significant result can still mean REMOVE.** The burden of "
        "proof sits with the expensive component. Something that cannot be shown "
        "to help and consumes most of the latency budget should go; something "
        "that cannot be shown to help but is free can stay, since removing it "
        "buys nothing and it may cover query types this eval set does not probe.",
        "",
        f"_Reproduce: `python -m scripts.decide_components --k {k} --eval {eval_path}`._",
    ]
    md = "\n".join(lines)
    with open(path, "w", encoding="utf-8") as f:
        f.write(md)
    print("\n" + md)
    logger.info(f"Wrote {path}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Decide whether components earn their place")
    p.add_argument("--eval", default="data/eval/qa_handwritten.json")
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--out-dir", default="data/eval")
    args = p.parse_args()
    run(args.eval, args.k, args.out_dir)
