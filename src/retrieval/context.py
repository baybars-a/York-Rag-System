"""Resolve selected anchors only against the lexical store pinned by this request."""

from dataclasses import replace
from typing import Any

from src.retrieval.scored import ScoredChunk


def with_context(bm: Any, chunks: list[ScoredChunk]) -> list[ScoredChunk]:
    """Carry contiguous surroundings out of retrieval, without changing model inputs."""

    def page(meta: dict) -> tuple:
        return meta.get("source_id"), meta.get("page_number"), meta.get("snapshot")

    keys = {page(c.metadata) for c in chunks if c.metadata.get("snapshot")}
    if not keys:
        return chunks
    pages: dict[tuple, list] = {k: [] for k in keys}
    for text, meta in zip(bm.documents, bm.metadatas, strict=True):
        if page(meta) in keys:
            pages[page(meta)].append((meta["start"], meta["end"], text))
    result = []
    for chunk in chunks:
        meta = chunk.metadata
        parts = sorted(pages[page(meta)])
        # Neither join across an unrecorded gap nor read from a live source file.
        left, right = meta["start"], meta["end"]
        span = chunk.text
        for a, b, text in reversed(parts):
            if a < left <= b and (parts[-1][1] <= 10000 or meta["start"] - a <= 4000):
                span = text[: left - a] + span
                left = a
        for a, b, text in parts:
            if a <= right < b and (parts[-1][1] <= 10000 or b - meta["end"] <= 4000):
                span += text[right - a :]
                right = b
        start, end = meta["start"] - left, meta["end"] - left
        if span[start:end] != chunk.text or len(span) != right - left:
            raise ValueError("Inconsistent passage")
        # Short policies keep all exceptions and escalation steps together.
        # For long pages show nearby complete lines only, including adjacent headings.
        if left or right < parts[-1][1]:
            i = span.rfind("\n", 0, max(0, start - 1100)) + 1
            j = span.find("\n", end + 1400)
            if j < 0:
                j = len(span)
            if (not i and left) or (j == len(span) and right < parts[-1][1]):
                result.append(replace(chunk, metadata={**meta, "_incomplete": True}))
                continue
            span, left = span[i:j], left + i
        result.append(replace(chunk, metadata={**meta, "_context": (left, span)}))
    return result


def passages(selected: list[ScoredChunk]) -> list[ScoredChunk]:
    """Deduplicate expanded passages. Keep the selecting chunk as the anchor ID."""
    out: list[ScoredChunk] = []
    seen: set[tuple] = set()
    for c in selected:
        if "_context" not in c.metadata:
            out.append(c)
            continue
        m = dict(c.metadata)
        left, text = m.pop("_context")
        key = m["source_id"], m.get("page_number"), left, len(text)
        if key in seen:
            continue
        seen.add(key)
        if m["start"] != left:
            m["section_id"] = ""
        m.update(start=left, end=left + len(text))
        out.append(replace(c, text=text, metadata=m))
    return out
