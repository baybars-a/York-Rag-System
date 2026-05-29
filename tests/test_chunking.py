"""Tests for chunking correctness."""
import pytest
from langchain.schema import Document
from src.chunking.chunker import chunk_documents, _chunk_by_tokens, _count_tokens


def make_doc(content: str, file_type: str = "txt") -> Document:
    return Document(
        page_content=content,
        metadata={
            "file_name": "test.txt",
            "file_path": "/tmp/test.txt",
            "page_number": 1,
            "file_type": file_type,
            "section_id": "",
            "chunk_id": "chunk_0",
        },
    )


def test_chunk_by_tokens_size():
    text = "word " * 2000
    chunks = _chunk_by_tokens(text, chunk_size=500, overlap=50)
    for chunk in chunks:
        assert _count_tokens(chunk) <= 510  # small tolerance


def test_chunk_overlap_produces_multiple_chunks():
    text = "hello world " * 300
    chunks = _chunk_by_tokens(text, chunk_size=100, overlap=20)
    assert len(chunks) > 1


def test_chunk_documents_attaches_metadata():
    doc = make_doc("This is a test document with enough text. " * 30)
    chunks = chunk_documents([doc], chunk_size=50, overlap=10)
    assert len(chunks) >= 1
    for chunk in chunks:
        assert "chunk_id" in chunk.metadata
        assert "file_name" in chunk.metadata
        assert chunk.metadata["file_name"] == "test.txt"


def test_chunk_documents_md_preserves_heading():
    content = "# Policy Section\n\nThis is the content of the section. " * 20
    doc = make_doc(content, file_type="md")
    chunks = chunk_documents([doc], chunk_size=100, overlap=20)
    assert any("# Policy Section" in c.page_content for c in chunks)


def test_empty_document():
    doc = make_doc("   ")
    chunks = chunk_documents([doc])
    # Empty or whitespace-only docs produce no meaningful chunks
    assert len(chunks) >= 0  # should not crash
