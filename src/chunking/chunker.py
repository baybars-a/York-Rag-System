import re
from typing import List, Dict

import tiktoken
from langchain_core.documents import Document

from src.utils.logger import get_logger

logger = get_logger(__name__)

_ENCODER = tiktoken.get_encoding("cl100k_base")


def _count_tokens(text: str) -> int:
    return len(_ENCODER.encode(text))


def _chunk_by_tokens(text: str, chunk_size: int, overlap: int) -> List[str]:
    """Split text into overlapping token-based chunks."""
    tokens = _ENCODER.encode(text)
    chunks: List[str] = []
    start = 0
    while start < len(tokens):
        end = min(start + chunk_size, len(tokens))
        chunk_tokens = tokens[start:end]
        chunks.append(_ENCODER.decode(chunk_tokens))
        if end >= len(tokens):
            break
        start += chunk_size - overlap
    return chunks


def _extract_sections(text: str) -> List[Dict[str, str]]:
    """Split markdown text into heading-anchored sections."""
    pattern = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)
    sections: List[Dict[str, str]] = []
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


def chunk_documents(
    documents: List[Document], chunk_size: int = 1000, overlap: int = 150
) -> List[Document]:
    """Metadata-aware chunking preserving headings and page provenance."""
    chunks: List[Document] = []
    chunk_id = 0

    for doc in documents:
        text = doc.page_content
        base_meta = doc.metadata.copy()
        file_type = base_meta.get("file_type", "txt")

        if file_type == "md":
            sections = _extract_sections(text)
            for section in sections:
                heading = section["heading"]
                heading_prefix = f"# {heading}\n\n" if heading else ""
                sub_chunks = _chunk_by_tokens(section["content"], chunk_size, overlap)
                for idx, sub in enumerate(sub_chunks):
                    content = heading_prefix + sub
                    meta = base_meta.copy()
                    meta["chunk_id"] = f"chunk_{chunk_id}"
                    meta["section_id"] = heading
                    meta["chunk_index"] = idx
                    chunks.append(Document(page_content=content, metadata=meta))
                    chunk_id += 1
        else:
            sub_chunks = _chunk_by_tokens(text, chunk_size, overlap)
            for idx, sub in enumerate(sub_chunks):
                meta = base_meta.copy()
                meta["chunk_id"] = f"chunk_{chunk_id}"
                meta["chunk_index"] = idx
                chunks.append(Document(page_content=sub, metadata=meta))
                chunk_id += 1

    logger.info(
        f"Chunked {len(documents)} documents → {len(chunks)} chunks "
        f"(size={chunk_size}, overlap={overlap})"
    )
    return chunks
