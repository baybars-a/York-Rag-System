"""Tests for chunking correctness."""

from __future__ import annotations

import pytest

from src.chunking.chunker import (
    _chunk_by_tokens,
    _count_tokens,
    _stable_chunk_id,
    chunk_documents,
)
from src.config.settings import settings
from src.retrieval.chunk import Chunk


def make_doc(content: str, file_type: str = "txt", path: str = "/tmp/test.txt") -> Chunk:
    return Chunk(
        page_content=content,
        metadata={
            "file_name": "test.txt",
            "file_path": path,
            "page_number": 1,
            "file_type": file_type,
            "section_id": "",
        },
    )


def test_chunk_by_tokens_respects_the_embedder_budget():
    text = "word " * 2000
    chunks = _chunk_by_tokens(text, chunk_size=200, overlap=40)
    for chunk in chunks:
        # encode→decode→encode is not a perfect round-trip: WordPiece may merge or
        # split a token at a chunk boundary. The slack is bounded and small, and
        # the invariant that matters is staying inside the model's 256-token limit.
        n = _count_tokens(chunk)
        assert n <= 210, f"Chunk exceeded the budget: {n} tokens"
        assert n <= settings.embedding_max_seq_length - 2


def test_chunk_overlap_produces_multiple_chunks():
    text = "hello world " * 300
    chunks = _chunk_by_tokens(text, chunk_size=100, overlap=20)
    assert len(chunks) > 1


def test_chunk_by_tokens_rejects_overlap_ge_chunk_size():
    """Guards the infinite loop: step = chunk_size - overlap must be positive."""
    with pytest.raises(ValueError, match="overlap"):
        _chunk_by_tokens("some text " * 50, chunk_size=50, overlap=50)
    with pytest.raises(ValueError, match="overlap"):
        _chunk_by_tokens("some text " * 50, chunk_size=50, overlap=80)


def test_chunk_documents_attaches_metadata():
    doc = make_doc("This is a test document with enough text. " * 30)
    chunks = chunk_documents([doc], chunk_size=50, overlap=10)
    assert len(chunks) >= 1
    for chunk in chunks:
        assert "chunk_id" in chunk.metadata
        assert chunk.metadata["file_name"] == "test.txt"


def test_chunk_documents_md_preserves_heading():
    """Covers the markdown branch, which the current corpus does not exercise."""
    content = "# Policy Section\n\nThis is the content of the section. " * 20
    doc = make_doc(content, file_type="md")
    chunks = chunk_documents([doc], chunk_size=100, overlap=20)
    assert any("# Policy Section" in c.page_content for c in chunks)


def test_empty_document_produces_no_chunks():
    chunks = chunk_documents([make_doc("   ")])
    assert len(chunks) == 0, "Whitespace-only documents should produce zero chunks"


def test_chunk_ids_are_stable_across_reingestion():
    """Content-addressed ids must not shift when other documents change."""
    doc = make_doc("Policy content that is long enough to chunk. " * 20)
    first = chunk_documents([doc], chunk_size=50, overlap=10)
    # Re-run with an unrelated document prepended — a global counter would
    # renumber every chunk here and invalidate the eval set's labels.
    other = make_doc("Unrelated. " * 40, path="/tmp/other.txt")
    second = chunk_documents([other, doc], chunk_size=50, overlap=10)
    second_for_doc = [c for c in second if c.metadata["file_path"] == "/tmp/test.txt"]

    assert [c.metadata["chunk_id"] for c in first] == [
        c.metadata["chunk_id"] for c in second_for_doc
    ]


def test_chunk_ids_are_unique_within_a_document():
    doc = make_doc("Distinct sentence number one. " * 60)
    chunks = chunk_documents([doc], chunk_size=40, overlap=5)
    ids = [c.metadata["chunk_id"] for c in chunks]
    assert len(ids) == len(set(ids))


def test_stable_chunk_id_is_content_addressed():
    a = _stable_chunk_id("/a.txt", 0, "text")
    assert a == _stable_chunk_id("/a.txt", 0, "text")
    assert a != _stable_chunk_id("/a.txt", 1, "text")
    assert a != _stable_chunk_id("/b.txt", 0, "text")
    assert a != _stable_chunk_id("/a.txt", 0, "other text")


# ── chunk id portability ─────────────────────────────────────────────────────
def test_chunk_ids_are_identical_across_path_separators():
    r"""A Windows-built index and a Linux-built index must share chunk ids.

    They did not. `file_path` is str(Path(docs_path) / name), so the same
    document is `data\documents\x.txt` on Windows and `data/documents/x.txt`
    on Linux; hashing that made every id platform-dependent. Nothing failed when
    it happened — both indexes worked — but every eval label carried between
    them missed, and the harness reported a clean 0% hit-rate at every k instead
    of an error.
    """
    from src.chunking.chunker import _stable_chunk_id

    windows = _stable_chunk_id(r"data\documents\policy.txt", 0, "some text")
    posix = _stable_chunk_id("data/documents/policy.txt", 0, "some text")
    assert windows == posix


def test_chunk_ids_do_not_depend_on_where_the_checkout_lives():
    """An absolute docs_path must not produce different ids from a relative one."""
    from src.chunking.chunker import _stable_chunk_id

    relative = _stable_chunk_id("data/documents/policy.txt", 3, "some text")
    absolute = _stable_chunk_id(
        "/home/runner/work/uniqna/data/documents/policy.txt", 3, "some text"
    )
    other_machine = _stable_chunk_id(
        r"C:\Users\x\Desktop\uniqna\data\documents\policy.txt", 3, "some text"
    )
    assert relative == absolute == other_machine


def test_chunk_ids_still_distinguish_documents_and_positions():
    """Portability must not come at the cost of collapsing distinct chunks."""
    from src.chunking.chunker import _stable_chunk_id

    base = _stable_chunk_id("data/documents/a.txt", 0, "text")
    assert base != _stable_chunk_id("data/documents/b.txt", 0, "text")
    assert base != _stable_chunk_id("data/documents/a.txt", 1, "text")
    assert base != _stable_chunk_id("data/documents/a.txt", 0, "different text")


def test_duplicate_file_names_are_rejected_rather_than_silently_colliding():
    """The vector store upserts by id, so a collision would drop a document
    from the index with no error and no log line."""
    import pytest

    from src.chunking.chunker import chunk_documents
    from src.retrieval.chunk import Chunk

    documents = [
        Chunk(
            page_content="first",
            metadata={"file_path": "data/a/policy.txt", "file_name": "policy.txt"},
        ),
        Chunk(
            page_content="second",
            metadata={"file_path": "data/b/policy.txt", "file_name": "policy.txt"},
        ),
    ]
    with pytest.raises(ValueError, match="share the file name"):
        chunk_documents(documents)
