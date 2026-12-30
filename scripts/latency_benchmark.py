"""Measure warm retrieval stages on the same positives and depth as component comparisons.

Timing a subset with --n yields an unmatched diagnostic only. Use --with-generation
to include local model time.
"""

import argparse
import json
import os
import statistics as stats
import time
from collections.abc import Callable
from typing import Any

from dotenv import load_dotenv

from src.config.settings import settings
from src.retrieval.rrf_fusion import rrf_fusion
from src.utils.logger import get_logger

load_dotenv()

logger = get_logger("latency_benchmark")


def _summary(samples: list[float]) -> dict[str, float]:
    s = sorted(samples)
    p95 = s[min(len(s) - 1, int(round(0.95 * (len(s) - 1))))] if s else 0.0
    return {
        "avg_ms": round(stats.mean(s), 2) if s else 0.0,
        "median_ms": round(stats.median(s), 2) if s else 0.0,
        "p95_ms": round(p95, 2),
        "n": len(s),
    }


def _time(fn: Callable[[], Any]) -> tuple[float, Any]:
    """Run `fn`, returning (elapsed_ms, result)."""
    t0 = time.perf_counter()
    out = fn()
    return (time.perf_counter() - t0) * 1000.0, out


def run(n: int | None, with_generation: bool, out_dir: str, eval_path: str, k: int) -> None:
    from src.evaluation.identity import checked_rows, fingerprint
    from src.ingestion.snapshot import current, open_pair
    from src.reranker.cross_encoder import CrossEncoderReranker

    rows = checked_rows(eval_path)
    data = [r for r in rows if r["in_scope"]]
    questions = [r["question"] for r in data[:n]]
    if not questions or k < 1 or (n is not None and n < 1):
        raise ValueError("Missing questions or invalid depth")
    key = fingerprint(rows, k, [])
    manifest = current()
    if manifest["snapshot"] != rows[0]["snapshot"]:
        raise ValueError("Index changed")
    bm25, vector = open_pair(manifest)
    reranker = CrossEncoderReranker()

    if with_generation:
        from src.llm.generator import generate_answer

    logger.info(f"Timing {len(questions)} queries (with_generation={with_generation})")

    timings: dict[str, list[float]] = {
        "bm25": [],
        "vector": [],
        "rrf_fusion": [],
        "cross_encoder": [],
        "retrieval_total": [],
    }
    if with_generation:
        timings["generation"] = []

    k_ret = max(settings.top_k_retrieve, k * 4)
    warm = questions[0]
    reranker.rerank(
        warm,
        rrf_fusion(
            bm25.query(warm, top_k=k_ret), vector.query(warm, top_k=k_ret), k=settings.rrf_k
        ),
        top_k=k,
    )

    for i, q in enumerate(questions, 1):
        t_all = time.perf_counter()
        # Loop variables are bound as defaults so each lambda captures this
        # iteration's values rather than the (mutating) loop variable.
        ms, bm25_res = _time(lambda q=q: bm25.query(q, top_k=k_ret))
        timings["bm25"].append(ms)
        ms, vec_res = _time(lambda q=q: vector.query(q, top_k=k_ret))
        timings["vector"].append(ms)
        ms, fused = _time(lambda b=bm25_res, v=vec_res: rrf_fusion(b, v, k=settings.rrf_k))
        timings["rrf_fusion"].append(ms)
        ms, final = _time(
            lambda q=q, c=fused: reranker.rerank(q, c, top_k=max(settings.top_k_rerank, k))
        )
        timings["cross_encoder"].append(ms)
        timings["retrieval_total"].append((time.perf_counter() - t_all) * 1000.0)

        if with_generation:
            ms, _ = _time(lambda q=q, c=final: generate_answer(q, c))
            timings["generation"].append(ms)
        if i % 10 == 0:
            logger.info(f"  {i}/{len(questions)} timed")

    report = {stage: _summary(vals) for stage, vals in timings.items()}
    if len(questions) == len(data) and current() == manifest:
        report["fingerprint"] = key
    _write(report, out_dir, len(questions), with_generation)


def _write(report: dict[str, dict], out_dir: str, n: int, with_generation: bool) -> None:
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "latency_results.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    order = ["bm25", "vector", "rrf_fusion", "cross_encoder", "retrieval_total"]
    if with_generation:
        order.append("generation")
    names = {
        "bm25": "BM25 lexical",
        "vector": "Vector (embed + ANN)",
        "rrf_fusion": "RRF fusion",
        "cross_encoder": "Cross-encoder rerank",
        "retrieval_total": "**Retrieval total**",
        "generation": "LLM generation (Ollama)",
    }
    lines = [
        "# Per-Stage Latency",
        "",
        f"Measured over {n} in-scope queries. Times are "
        "wall-clock per query; embedding and reranker models were warm.",
        "",
        "| Stage | Avg | Median | P95 |",
        "|-------|----:|-------:|----:|",
    ]
    for stage in order:
        m = report[stage]
        lines.append(
            f"| {names[stage]} | {m['avg_ms']:.1f} ms | {m['median_ms']:.1f} ms | "
            f"{m['p95_ms']:.1f} ms |"
        )

    ce = report["cross_encoder"]["avg_ms"]
    rt = report["retrieval_total"]["avg_ms"]
    share = f"{ce / rt:.0%}" if rt else "n/a"
    lines += [
        "",
        f"The cross-encoder used {share} of measured retrieval time.",
        "Generation is only measured with --with-generation.",
    ]
    md = "\n".join(lines)
    with open(os.path.join(out_dir, "latency_report.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print("\n" + md)
    logger.info(f"Wrote {out_dir}/latency_report.md and latency_results.json")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Per-stage latency benchmark")
    p.add_argument("--n", type=int, default=None)
    p.add_argument("--eval", default="runs/v2/manual.json")
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--with-generation", action="store_true")
    p.add_argument("--out-dir", default="runs/v2")
    args = p.parse_args()
    run(args.n, args.with_generation, args.out_dir, args.eval, args.k)
