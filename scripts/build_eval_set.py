#!/usr/bin/env python3
"""
Build a *known-item* retrieval evaluation set.

Methodology
-----------
We re-run the exact ingest pipeline (load → chunk) so chunk_ids match the
live index, sample N chunks, and ask the LLM to write a question whose answer
lives in that chunk. The chunk's id becomes the single ground-truth relevant
label for that question.

This measures: "given a question derived from chunk X, does the retriever
surface chunk X?" — a legitimate, fully-automatic proxy for retrieval quality.

Known limitations (state these in any writeup):
  * One relevant chunk per question (real questions may have several).
  * Questions are model-generated, so they share vocabulary with the source
    chunk, which flatters lexical (BM25) retrieval somewhat.
  * Out-of-scope queries are appended separately to probe refusal, not ranking.

Usage:
    python -m scripts.build_eval_set --n 50 --out runs/v2/legacy.json
"""

import argparse
import json
import os
import random
import sys

from dotenv import load_dotenv
from openai import OpenAI

from src.config.settings import settings
from src.utils.logger import get_logger

load_dotenv()

logger = get_logger("build_eval_set")

_client = OpenAI(base_url=f"{settings.ollama_host}/v1", api_key="ollama")

_Q_PROMPT = """\
You are writing ONE evaluation question for a university-policy search system.
The question must be answerable using ONLY the excerpt below, and must use
specific terms from it so it is clearly about this policy.

Return ONLY the question text — no preamble, no answer, no quotes.

EXCERPT:
{excerpt}

QUESTION:"""

_OUT_OF_SCOPE = [
    "What is the weather forecast for campus tomorrow?",
    "Who won the football championship last year?",
    "How do I reset my Netflix password?",
    "What is the best pizza place near campus?",
]


def _make_question(excerpt: str) -> str | None:
    try:
        resp = _client.chat.completions.create(
            model=settings.llm_model,
            messages=[{"role": "user", "content": _Q_PROMPT.format(excerpt=excerpt[:1500])}],
            temperature=0.4,
            max_tokens=80,
        )
        q = (resp.choices[0].message.content or "").strip().strip('"').split("\n")[0]
        return q or None
    except Exception as exc:
        logger.warning(f"Question generation failed: {exc}")
        return None


def main(n: int, out_path: str, min_chars: int) -> None:
    # Legacy generator output is a proposal, never an input to document-v2 scorers.
    from src.ingestion.snapshot import current, records
    from src.retrieval.chunk import Chunk

    stored = records(current())
    chunks = [Chunk(t, m) for t, m in zip(stored["documents"], stored["metadatas"], strict=True)]
    documents = chunks
    if not documents:
        logger.error("No documents found — add files to data/documents first.")
        sys.exit(1)

    # Only sample chunks with enough substance to ask a real question about.
    candidates = [c for c in chunks if len(c.page_content) >= min_chars]
    sampled = random.sample(candidates, min(n, len(candidates)))
    logger.info(f"Sampling {len(sampled)} of {len(chunks)} chunks for known-item QA")

    eval_set = []
    for i, chunk in enumerate(sampled, 1):
        q = _make_question(chunk.page_content)
        if not q:
            continue
        eval_set.append(
            {
                "question": q,
                "anchor": chunk.metadata["chunk_id"],
                "review": "requires adjudication",
                "quote": chunk.page_content,
                "start": chunk.metadata["start"],
                "end": chunk.metadata["end"],
                "page": chunk.metadata.get("page_number"),
                "snapshot": chunk.metadata["snapshot"],
                "source_file": chunk.metadata.get("file_name", ""),
                "in_scope": True,
            }
        )
        if i % 10 == 0:
            logger.info(f"  generated {len(eval_set)} questions…")

    for q in _OUT_OF_SCOPE:
        eval_set.append(
            {"question": q, "relevant_chunk_ids": [], "source_file": "", "in_scope": False}
        )

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(eval_set, f, indent=2, ensure_ascii=False)

    in_scope = sum(1 for e in eval_set if e["in_scope"])
    logger.info(f"Wrote {len(eval_set)} items ({in_scope} in-scope) → {out_path}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Build a known-item retrieval eval set")
    p.add_argument("--n", type=int, default=50, help="Number of in-scope questions")
    p.add_argument("--out", default="runs/v2/legacy.json", help="Output JSON path")
    p.add_argument("--min-chars", type=int, default=400, help="Min chunk length to sample")
    args = p.parse_args()
    main(args.n, args.out, args.min_chars)
