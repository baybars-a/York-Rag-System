#!/usr/bin/env python3
"""
Run document ingestion: load → chunk → embed → BM25 index.

Usage:
    python scripts/ingest.py
    python scripts/ingest.py --docs-path /path/to/docs
"""
import argparse
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from dotenv import load_dotenv
load_dotenv()

from src.ingestion.document_loader import load_documents
from src.chunking.chunker import chunk_documents
from src.vectorstore.chroma_store import ChromaVectorStore
from src.bm25.bm25_index import BM25Index
from src.config.settings import settings
from src.utils.logger import get_logger

logger = get_logger("ingest")


def main(docs_path: str | None = None) -> None:
    docs_path = docs_path or settings.docs_path
    logger.info(f"Ingestion started", extra={"docs_path": docs_path})

    documents = load_documents(docs_path)
    if not documents:
        logger.error("No documents found — add files to the documents directory.")
        sys.exit(1)

    chunks = chunk_documents(documents, settings.chunk_size, settings.chunk_overlap)

    
    vector_store = ChromaVectorStore()
    vector_store.add_documents(chunks)
    logger.info(f"ChromaDB: {vector_store.get_collection_count()} chunks indexed")

    
    bm25 = BM25Index()
    bm25.build(chunks)

    logger.info("Ingestion complete ✓")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest documents into the RAG system")
    parser.add_argument("--docs-path", default=None, help="Override documents directory")
    args = parser.parse_args()
    main(args.docs_path)
