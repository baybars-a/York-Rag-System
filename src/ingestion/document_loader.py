from pathlib import Path
from typing import List

import pypdf
from langchain_core.documents import Document

from src.utils.logger import get_logger

logger = get_logger(__name__)


def load_pdf(file_path: Path) -> List[Document]:
    documents: List[Document] = []
    with open(file_path, "rb") as f:
        reader = pypdf.PdfReader(f)
        total_pages = len(reader.pages)
        for page_num, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            if text.strip():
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
    return documents


def load_txt(file_path: Path) -> List[Document]:
    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()
    return [
        Document(
            page_content=content,
            metadata={
                "file_name": file_path.name,
                "file_path": str(file_path),
                "page_number": "",
                "total_pages": "",
                "file_type": "txt",
                "section_id": "",
            },
        )
    ]


def load_md(file_path: Path) -> List[Document]:
    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()
    return [
        Document(
            page_content=content,
            metadata={
                "file_name": file_path.name,
                "file_path": str(file_path),
                "page_number": "",
                "total_pages": "",
                "file_type": "md",
                "section_id": "",
            },
        )
    ]


def load_documents(docs_path: str) -> List[Document]:
    path = Path(docs_path)
    if not path.exists():
        logger.error(f"Documents path does not exist: {docs_path}")
        return []

    documents: List[Document] = []
    for file_path in sorted(path.rglob("*")):
        if not file_path.is_file():
            continue
        suffix = file_path.suffix.lower()
        try:
            if suffix == ".pdf":
                docs = load_pdf(file_path)
                documents.extend(docs)
                logger.info(f"Loaded PDF: {file_path.name} ({len(docs)} pages)")
            elif suffix == ".txt":
                docs = load_txt(file_path)
                documents.extend(docs)
                logger.info(f"Loaded TXT: {file_path.name}")
            elif suffix == ".md":
                docs = load_md(file_path)
                documents.extend(docs)
                logger.info(f"Loaded MD: {file_path.name}")
        except Exception as exc:
            logger.error(f"Failed to load {file_path.name}: {exc}")

    logger.info(f"Total raw documents loaded: {len(documents)}")
    return documents
