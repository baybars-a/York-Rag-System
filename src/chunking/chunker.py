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
    return AutoTokenizer.from_pretrained(name)


def _count_tokens(text: str, model_name: str | None = None) -> int:
    """Number of WordPiece tokens the embedder will see (excluding [CLS]/[SEP])."""
    return len(get_tokenizer(model_name).encode(text, add_special_tokens=False))


def _document_identity(file_path: str) -> str:
    """The document component of a chunk id, independent of platform and location.

    `file_path` arrives as `str(Path(docs_path) / name)`, so the same document is
    `data\\documents\\x.txt` on Windows and `data/documents/x.txt` on Linux, and
    an absolute `docs_path` gives a third spelling again. Hashing that string
    directly made every chunk id depend on the operating system and the location
    of the checkout: an index built on Windows shared *no* chunk ids with one
    built on Linux from identical documents.

    Nothing failed when that happened. Both indexes were internally consistent
    and retrieval worked normally on each. What broke was any label set carried
    between them — every gold chunk id missed, and the evaluation harness
    reported a clean 0% hit-rate at every k rather than an error.

    Only the file name is used. It is stable across operating systems, across
    absolute and relative `docs_path`, and across the location of the checkout.
    """
    return PurePosixPath(file_path.replace("\\", "/")).name or file_path


def _stable_chunk_id(file_path: str, chunk_index: int, text: str) -> str:
    """Content-addressed chunk id — stable across re-ingestion and across machines.

    A global counter would renumber every chunk whenever a document is added or
    removed, silently invalidating every chunk_id label in the eval set."""
    payload = f"{_document_identity(file_path)}::{chunk_index}::{text}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _chunk_by_tokens(text: str, chunk_size: int, overlap: int) -> list[str]:
    """Split text into overlapping chunks of at most `chunk_size` model tokens."""
    if overlap >= chunk_size:
        raise ValueError(f"overlap ({overlap}) must be < chunk_size ({chunk_size})")

    tokenizer = get_tokenizer()
    tokens = tokenizer.encode(text, add_special_tokens=False)
    chunks: list[str] = []
    step = chunk_size - overlap
    start = 0
    while start < len(tokens):
        end = min(start + chunk_size, len(tokens))
        chunks.append(tokenizer.decode(tokens[start:end]))
        if end >= len(tokens):
            break
        start += step
    return chunks


def _extract_sections(text: str) -> list[dict[str, str]]:
    """Split markdown text into heading-anchored sections.

    NOTE: not exercised by the current corpus (0 .md files — it is .txt and .pdf).
    Retained because the loader still accepts .md; covered by
    tests/test_chunking.py::test_chunk_documents_md_preserves_heading.
    """
    pattern = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)
    sections: list[dict[str, str]] = []
    last_end = 0
    current_heading: str = ""

    for match in pattern.finditer(text):
        segment = text[last_end : match.start()].strip()
        if segment:
            sections.append({"heading": current_heading, "content": segment})
        current_heading = match.group(2).strip()
        last_end = match.end()

    tail = text[last_end:].strip()
    if tail:
        sections.append({"heading": current_heading, "content": tail})

    return [s for s in sections if s["content"]]


def _assert_unique_document_identities(documents: list[Chunk]) -> None:
    """Refuse to chunk a corpus where two documents share a file name.

    Chunk ids are keyed on the file name rather than the full path, which is what
    makes them portable across operating systems. The cost is that two documents
    with the same name in different subdirectories would produce colliding ids,
    and the collision would be invisible: the vector store upserts by id, so the
    second document would silently overwrite the first and part of the corpus
    would vanish from the index with no error and no log line.

    The corpus is flat today, so this never fires. It exists because the failure
    it guards against is silent, and the loader walks subdirectories.
    """
    by_identity: dict[str, str] = {}
    for doc in documents:
        meta = doc.metadata
        path = str(meta.get("file_path", meta.get("file_name", "")))
        if not path:
            continue
        identity = _document_identity(path)
        seen = by_identity.setdefault(identity, path)
        if seen != path:
            raise ValueError(
                f"Two documents share the file name {identity!r} "
                f"({seen} and {path}). Chunk ids are keyed on the file name so "
                "they stay portable across platforms, so this would silently "
                "collide and drop one document from the index. Rename one."
            )


def chunk_documents(
    documents: list[Chunk],
    chunk_size: int | None = None,
    overlap: int | None = None,
) -> list[Chunk]:
    """Metadata-aware chunking preserving headings and page provenance."""
    chunk_size = chunk_size if chunk_size is not None else settings.chunk_size
    overlap = overlap if overlap is not None else settings.chunk_overlap
    if overlap >= chunk_size:
        raise ValueError(f"overlap ({overlap}) must be < chunk_size ({chunk_size})")

    chunks: list[Chunk] = []
    _assert_unique_document_identities(documents)

    for doc in documents:
        text = doc.page_content
        base_meta = doc.metadata.copy()
        file_type = base_meta.get("file_type", "txt")
        file_path = str(base_meta.get("file_path", base_meta.get("file_name", "")))
        # Runs across the whole document so ids are unique within a file even when
        # markdown sections restart their own numbering.
        doc_index = 0

        if file_type == "md":
            for section in _extract_sections(text):
                heading = section["heading"]
                heading_prefix = f"# {heading}\n\n" if heading else ""
                for idx, sub in enumerate(
                    _chunk_by_tokens(section["content"], chunk_size, overlap)
                ):
                    content = heading_prefix + sub
                    meta = base_meta.copy()
                    meta["chunk_id"] = _stable_chunk_id(file_path, doc_index, content)
                    meta["section_id"] = heading
                    meta["chunk_index"] = idx
                    chunks.append(Chunk(page_content=content, metadata=meta))
                    doc_index += 1
        else:
            for idx, sub in enumerate(_chunk_by_tokens(text, chunk_size, overlap)):
                meta = base_meta.copy()
                meta["chunk_id"] = _stable_chunk_id(file_path, doc_index, sub)
                meta["chunk_index"] = idx
                chunks.append(Chunk(page_content=sub, metadata=meta))
                doc_index += 1

    logger.info(
        f"Chunked {len(documents)} documents → {len(chunks)} chunks "
        f"(size={chunk_size}, overlap={overlap}, tokenizer={settings.embedding_model})"
    )
    return chunks
