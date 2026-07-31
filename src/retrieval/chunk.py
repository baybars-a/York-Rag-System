"""The document/chunk container used throughout the pipeline.

Replaces `langchain_core.documents.Document`, which was the only thing three
LangChain packages were pulled in for.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Chunk:
    """A piece of text plus its provenance metadata."""

    page_content: str
    metadata: dict[str, Any] = field(default_factory=dict)


# `Document` is kept as an alias so the ingestion stage (which handles whole
# files, not chunks) reads naturally.
Document = Chunk
