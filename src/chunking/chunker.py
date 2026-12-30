"""Token-based chunking sized in the *embedding model's own* tokenizer.

Chunk length must be denominated in the tokenizer of the model that will consume
the chunk. Sizing with a different tokenizer (e.g. OpenAI's cl100k_base) produces
chunks that silently overflow the embedder's `max_seq_length` and get truncated,
so the tail of every chunk is never embedded and never retrievable.
"""

from __future__ import annotations

import functools
import hashlib
import re
from pathlib import PurePosixPath

from src.config.settings import settings
from src.retrieval.chunk import Chunk
from src.utils.logger import get_logger

logger = get_logger(__name__)


def _qualified_model_name(name: str) -> str:
    """SentenceTransformers accepts bare names; AutoTokenizer needs the full repo id."""
    return name if "/" in name else f"sentence-transformers/{name}"


@functools.lru_cache(maxsize=4)
def get_tokenizer(model_name: str | None = None):
    """The embedding model's tokenizer. Imported lazily — `transformers` is slow
    to import and chunking is not on the query path."""
    from transformers import AutoTokenizer

    name = _qualified_model_name(model_name or settings.embedding_model)
    return AutoTokenizer.from_pretrained(name, revision=settings.embedding_revision)


def _count_tokens(text: str, model_name: str | None = None) -> int:
    """Number of WordPiece tokens the embedder will see (excluding [CLS]/[SEP])."""
    return len(get_tokenizer(model_name).encode(text, add_special_tokens=False))


def _stable_chunk_id(
    file_path: str,
    chunk_index: int,
    text: str,
    *,
    source_id: str = "",
    page: int = 0,
    start: int = 0,
    revision: str = "",
) -> str:
    import json

    source = source_id.replace("\\", "/") or PurePosixPath(file_path.replace("\\", "/")).name
    payload = json.dumps(
        ["v2", source, revision, page, start, chunk_index, text], ensure_ascii=False
    )
    return hashlib.sha256(payload.encode()).hexdigest()[:32]


def _windows(text: str, chunk_size: int, overlap: int):
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("Invalid overlap")
    tok = get_tokenizer()
    budget = min(chunk_size, settings.embedding_max_seq_length - tok.num_special_tokens_to_add())
    if budget <= overlap:
        raise ValueError("Insufficient token budget for overlap")
    offsets = tok(text, return_offsets_mapping=True, add_special_tokens=False)["offset_mapping"]
    i = 0
    while i < len(offsets):
        j = min(i + budget, len(offsets))
        left = 0 if i == 0 else offsets[i][0]
        while j > i:
            right = len(text) if j == len(offsets) else offsets[j - 1][1]
            if _count_tokens(text[left:right]) <= budget:
                break
            j -= 1
        if j == i:
            raise ValueError("Unable to fit source span")
        yield left, right
        if j == len(offsets):
            break
        i = max(i + 1, j - overlap)


def _chunk_by_tokens(text: str, chunk_size: int, overlap: int) -> list[str]:
    return [text[a:b] for a, b in _windows(text, chunk_size, overlap)]


def chunk_documents(
    documents: list[Chunk], chunk_size: int | None = None, overlap: int | None = None
) -> list[Chunk]:
    """Index exact source windows. Headings are part of the input, never an extra prefix."""
    size = settings.chunk_size if chunk_size is None else chunk_size
    stride = settings.chunk_overlap if overlap is None else overlap
    seen: dict[str, str] = {}
    chunks = []
    for doc in documents:
        text = doc.page_content
        base = doc.metadata
        path = str(base.get("file_path", base.get("file_name", "")))
        source = base.get("source_id") or PurePosixPath(path.replace("\\", "/")).name
        if seen.setdefault(source, path) != path:
            raise ValueError(f"Ambiguous sources share the file name {source}")
        revision = base.get("revision") or hashlib.sha256(text.encode()).hexdigest()
        headings = (
            list(re.finditer(r"^#{1,6}\s+(.+)$", text, re.M))
            if base.get("file_type") == "md"
            else []
        )
        for index, (a, b) in enumerate(_windows(text, size, stride)):
            content = text[a:b]
            section = next(
                (m[1] for m in reversed(headings) if m.start() <= a), base.get("section_id", "")
            )
            cid = _stable_chunk_id(
                path,
                index,
                content,
                source_id=source,
                page=base.get("page_number", 0),
                start=a,
                revision=revision,
            )
            chunks.append(
                Chunk(
                    content,
                    {
                        **base,
                        "source_id": source,
                        "revision": revision,
                        "section_id": section,
                        "start": a,
                        "end": b,
                        "chunk_id": cid,
                        "chunk_index": index,
                    },
                )
            )
    return chunks
