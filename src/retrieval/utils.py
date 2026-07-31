"""Shared retrieval helpers.

`compute_agreement` used to exist in two places with different semantics — one
falling back to `chunk_id` when `file_name` was missing, the other comparing the
raw `.get("file_name")` results, where two missing values compared equal and
counted as agreement. Both are consolidated here.
"""
from __future__ import annotations

from collections.abc import Sequence

from src.retrieval.scored import ScoredChunk


def chunk_file(chunk: ScoredChunk) -> str | None:
    """The chunk's source-file identifier, or None when it is unknown.

    Deliberately does NOT fall back to `chunk_id`: that conflates per-chunk
    identity with per-document grouping, so two chunks of the same file would
    look like different sources.
    """
    return chunk.file_name


def compute_agreement(
    bm25_results: Sequence[ScoredChunk], vector_results: Sequence[ScoredChunk]
) -> float:
    """Jaccard overlap of the source files the two retrievers returned.

    Returns 0.0 when either list is empty or carries no usable file metadata —
    "unknown" is not evidence of agreement.
    """
    bm25_files = {chunk_file(c) for c in bm25_results}
    vec_files = {chunk_file(c) for c in vector_results}
    bm25_files.discard(None)
    vec_files.discard(None)
    if not bm25_files or not vec_files:
        return 0.0
    return len(bm25_files & vec_files) / len(bm25_files | vec_files)


def top_doc_agreement(
    bm25_results: Sequence[ScoredChunk], vector_results: Sequence[ScoredChunk]
) -> float:
    """1.0 when both retrievers rank the *same source file* first, else 0.0.

    Two unknown file names do not agree.
    """
    if not bm25_results or not vector_results:
        return 0.0
    bm25_top = chunk_file(bm25_results[0])
    vec_top = chunk_file(vector_results[0])
    if bm25_top is None or vec_top is None:
        return 0.0
    return 1.0 if bm25_top == vec_top else 0.0
