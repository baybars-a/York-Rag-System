from __future__ import annotations

from pathlib import Path

import pypdf

from src.retrieval.chunk import Document
from src.utils.logger import get_logger

logger = get_logger(__name__)


# Max file size allowed to prevent DoS (50 MB)
MAX_FILE_SIZE = 50 * 1024 * 1024

_REPLACEMENT_CHAR = "�"


def _read_text(file_path: Path) -> str | None:
    """Read a text file, bounded by MAX_FILE_SIZE, warning on decode losses.

    Reads through the already-open handle rather than stat()-ing first, so a file
    that grows between the size check and the read cannot exceed the cap.
    """
    with open(file_path, "rb") as f:
        raw = f.read(MAX_FILE_SIZE + 1)
    if len(raw) > MAX_FILE_SIZE:
        logger.error(f"File too large, skipping: {file_path.name} (>{MAX_FILE_SIZE} bytes)")
        return None
    text = raw.decode("utf-8", errors="replace")
    if _REPLACEMENT_CHAR in text:
        logger.warning(
            f"Non-UTF-8 bytes in {file_path.name} — some characters were replaced"
        )
    return text


def load_pdf(file_path: Path) -> list[Document]:
    documents: list[Document] = []
    with open(file_path, "rb") as f:
        head = f.read(MAX_FILE_SIZE + 1)
        if len(head) > MAX_FILE_SIZE:
            logger.error(
                f"PDF too large, skipping: {file_path.name} (>{MAX_FILE_SIZE} bytes)"
            )
            return []
        f.seek(0)
        reader = pypdf.PdfReader(f)
        total_pages = len(reader.pages)
        empty_pages = 0
        for page_num, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            if not text.strip():
                empty_pages += 1
                continue
            documents.append(
                Document(
                    page_content=text,
                    metadata={
                        "file_name": file_path.name,
                        "file_path": str(file_path),
                        "page_number": page_num + 1,
                        "total_pages": total_pages,
                        "file_type": "pdf",
                        "section_id": "",
                    },
                )
            )
    if empty_pages:
        logger.warning(
            f"{file_path.name}: {empty_pages}/{total_pages} pages yielded no text — "
            f"likely scanned images; OCR would be needed to index them"
        )
    return documents


def _load_plain(file_path: Path, file_type: str) -> list[Document]:
    content = _read_text(file_path)
    if content is None:
        return []
    return [
        Document(
            page_content=content,
            metadata={
                "file_name": file_path.name,
                "file_path": str(file_path),
                # No page_number key at all: .txt/.md have no pages, and an empty
                # string here made 96% of citations render "page " with a blank.
                "total_pages": "",
                "file_type": file_type,
                "section_id": "",
            },
        )
    ]


def load_txt(file_path: Path) -> list[Document]:
    return _load_plain(file_path, "txt")


def load_md(file_path: Path) -> list[Document]:
    return _load_plain(file_path, "md")


_LOADERS = {".pdf": load_pdf, ".txt": load_txt, ".md": load_md}


def load_documents(docs_path: str) -> list[Document]:
    path = Path(docs_path)
    if not path.exists():
        logger.error(f"Documents path does not exist: {docs_path}")
        return []

    documents: list[Document] = []
    for file_path in sorted(path.rglob("*")):
        # rglob follows directory symlinks, so a link pointing outside the corpus
        # would silently pull arbitrary files into the index.
        if file_path.is_symlink():
            logger.warning(f"Skipping symlink: {file_path}")
            continue
        if not file_path.is_file():
            continue
        loader = _LOADERS.get(file_path.suffix.lower())
        if loader is None:
            continue
        try:
            docs = loader(file_path)
        except Exception as exc:
            logger.exception(f"Failed to load {file_path.name}: {exc}")
            continue
        documents.extend(docs)
        kind = file_path.suffix.lstrip(".").upper()
        logger.info(f"Loaded {kind}: {file_path.name} ({len(docs)} documents)")

    logger.info(f"Total raw documents loaded: {len(documents)}")
    return documents
