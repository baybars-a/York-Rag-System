"""Paired document-ranking and gate diagnostics on the same warm stores."""

import json
import statistics
from math import comb
from pathlib import Path
from time import perf_counter

from src.config.settings import settings
from src.evaluation.identity import checked_rows, fingerprint
from src.llm.generator import gate_decision
from src.retrieval.pipeline import RetrievalPipeline

rows = checked_rows("runs/v2/manual.json")
if settings.adaptive_rerank or settings.rerank_skip_on_agreement:
    raise AssertionError("Disable adaptive ranking and agreement skips for paired measurement")
pipeline = RetrievalPipeline(pinned=rows[0]["snapshot"])
pipeline.retrieve(rows[0]["question"])
report = {"fingerprint": fingerprint(rows, 5, []), "snapshot": rows[0]["snapshot"]}
for depth in [20, 40]:
    details = []
    for item in rows:
        start = perf_counter()
        r = pipeline.retrieve(item["question"], top_k_retrieve=depth, top_k_rerank=10)
        duration = round((perf_counter() - start) * 1000, 2)
        ce = r["reranked_results"]
        hybrid = r["fused_results"]
        adaptive = ce if ce and ce[0].score >= settings.rerank_trust_threshold else hybrid
        arms = {"dense": r["vector_results"], "hybrid": hybrid, "ce": ce, "adaptive": adaptive}
        gold = set(item["relevant_chunk_ids"])
        row = {
            "id": item["id"],
            "family": item["family"],
            "positive": item["in_scope"],
            "ms": duration,
        }
        for mode, chunks in arms.items():
            row[mode] = next((i for i, c in enumerate(chunks[:5], 1) if c.chunk_id in gold), None)
            row[mode + "_open"] = not gate_decision(chunks)[0]
        details.append(row)
    positives = [d for d in details if d["positive"]]
    negatives = [d for d in details if not d["positive"]]
    summary = {}
    for m in arms:
        plus = sum(bool(d[m]) and not d["hybrid"] for d in positives)
        minus = sum(not d[m] and bool(d["hybrid"]) for d in positives)
        n = plus + minus
        summary[m] = dict(
            hit=sum(bool(d[m]) for d in positives),
            positive_refused=sum(not d[m + "_open"] for d in positives),
            negative_open=sum(d[m + "_open"] for d in negatives),
            hit_open=sum(bool(d[m]) and d[m + "_open"] for d in positives),
            miss_open=sum(not d[m] and d[m + "_open"] for d in positives),
            gain_vs_hybrid=plus,
            loss_vs_hybrid=minus,
            paired_p=min(1, 2 * sum(comb(n, i) for i in range(min(plus, minus) + 1)) / 2**n),
        )
    report[str(depth)] = {
        "summary": summary,
        "median_ms": statistics.median(d["ms"] for d in details),
        "rows": details,
    }
    print(depth, summary, flush=True)

Path("runs/v2/paired.json").write_text(json.dumps(report, indent=2))
