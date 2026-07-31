#!/usr/bin/env python3
"""
Compile the hand-written eval set into the ablation-compatible label format.

Why this exists
---------------
`scripts/build_eval_set.py` generates questions *from* chunks, so the label is a
single positional chunk_id and the questions share vocabulary with their source
(which flatters lexical retrieval — a caveat stated in the README). This script
takes the opposite, higher-signal approach:

  * Questions are written by a human in natural, paraphrased language
    (`data/eval/handwritten_questions.jsonl`), so they do NOT share vocabulary
    with the source policy.
  * Ground truth is the *source document(s)*, not a positional chunk. A human can
    reliably say "this policy answers the question"; they cannot reliably point at
    "chunk_734". At build time we re-run the exact load->chunk pipeline the index
    uses and expand each target document into the set of all chunk_ids it owns.

The result is a document-level known-item retrieval label: recall@k asks
"did a chunk from the correct policy surface in the top-k?". A question may list
several acceptable source files (e.g. a policy and its companion procedure); any
chunk from any of them counts as a hit.

Output schema matches `scripts/ablation.py` exactly, so the benchmark runs on
this set unchanged:

    {"question": str, "relevant_chunk_ids": [str, ...],
     "source_file": str, "in_scope": bool}

Usage:
    python -m scripts.build_handwritten_eval
    python -m scripts.build_handwritten_eval --src data/eval/handwritten_questions.jsonl \
        --out data/eval/qa_handwritten.json
"""

import argparse
import json
import os
import sys
from collections import defaultdict

from dotenv import load_dotenv

from src.chunking.chunker import chunk_documents
from src.config.settings import settings
from src.ingestion.document_loader import load_documents
from src.utils.logger import get_logger

load_dotenv()

logger = get_logger("build_handwritten_eval")


def _load_source(src_path: str) -> list[dict]:
    items = []
    with open(src_path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError as exc:
                logger.error(f"{src_path}:{lineno}: invalid JSON — {exc}")
                sys.exit(1)
    return items


def _build_file_to_chunks() -> dict[str, list[str]]:
    """Map source file_name -> ordered list of chunk_ids, via the live pipeline."""
    documents = load_documents(settings.docs_path)
    if not documents:
        logger.error("No documents found — add files to data/documents first.")
        sys.exit(1)
    chunks = chunk_documents(documents, settings.chunk_size, settings.chunk_overlap)
    file_to_chunks: dict[str, list[str]] = defaultdict(list)
    for c in chunks:
        file_to_chunks[c.metadata.get("file_name", "")].append(c.metadata["chunk_id"])
    logger.info(
        f"Indexed {len(chunks)} chunks across {len(file_to_chunks)} source files "
        f"(size={settings.chunk_size}, overlap={settings.chunk_overlap})"
    )
    return file_to_chunks


def main(src_path: str, out_path: str) -> None:
    source = _load_source(src_path)
    file_to_chunks = _build_file_to_chunks()
    known_files: set[str] = set(file_to_chunks)

    eval_set = []
    missing: list[str] = []
    empty: list[str] = []

    for item in source:
        in_scope = bool(item.get("in_scope", True))
        files = item.get("source_files", []) or []

        if in_scope and not files:
            logger.error(f"{item.get('id')}: in-scope question has no source_files.")
            sys.exit(1)

        relevant: list[str] = []
        for fn in files:
            if fn not in known_files:
                missing.append(f"{item.get('id')} -> {fn}")
                continue
            if not file_to_chunks[fn]:
                empty.append(f"{item.get('id')} -> {fn}")
            relevant.extend(file_to_chunks[fn])

        eval_set.append(
            {
                "question": item["question"],
                "relevant_chunk_ids": relevant,
                "source_file": ", ".join(files),
                "in_scope": in_scope,
                "id": item.get("id", ""),
            }
        )

    if missing:
        logger.error(
            "Referenced source files not present in the corpus (fix the filename "
            "in the .jsonl, or add the document):\n  " + "\n  ".join(missing)
        )
        sys.exit(1)
    if empty:
        logger.warning("Source files that produced zero chunks:\n  " + "\n  ".join(empty))

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(eval_set, f, indent=2, ensure_ascii=False)

    in_scope_n = sum(1 for e in eval_set if e["in_scope"])
    avg_labels = (
        sum(len(e["relevant_chunk_ids"]) for e in eval_set if e["in_scope"]) / in_scope_n
        if in_scope_n
        else 0
    )
    logger.info(
        f"Wrote {len(eval_set)} items ({in_scope_n} in-scope, "
        f"{len(eval_set) - in_scope_n} out-of-scope) -> {out_path}"
    )
    logger.info(f"Avg relevant chunks per in-scope question: {avg_labels:.1f}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Compile hand-written eval labels")
    p.add_argument("--src", default="data/eval/handwritten_questions.jsonl")
    p.add_argument("--out", default="data/eval/qa_handwritten.json")
    args = p.parse_args()
    main(args.src, args.out)
