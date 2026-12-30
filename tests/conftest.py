"""Shared fixtures.

Model loading is deliberately kept out of collection: `transformers`, `torch` and
`sentence_transformers` cost tens of seconds to import, and only a couple of
tests need them. Anything heavy is imported inside a session-scoped fixture.
"""

from __future__ import annotations

import os

import pytest

# Keep `api.main` importable without a configured shared secret.
os.environ.setdefault("TESTING", "1")

from src.retrieval.scored import ScoredChunk, ScoreType  # noqa: E402


@pytest.fixture(scope="session")
def tokenizer():
    from src.chunking.chunker import get_tokenizer

    return get_tokenizer()


def make_chunk(
    chunk_id: str = "c0",
    text: str = "policy text",
    score: float = 0.9,
    score_type: ScoreType = ScoreType.CROSS_ENCODER,
    file_name: str = "policy.pdf",
    page_number: int | None = 1,
) -> ScoredChunk:
    """Build a ScoredChunk for tests without repeating the metadata boilerplate."""
    meta: dict = {"chunk_id": chunk_id, "file_name": file_name, "section_id": ""}
    if page_number is not None:
        meta["page_number"] = page_number
    return ScoredChunk(text=text, metadata=meta, score=score, score_type=score_type)


@pytest.fixture
def chunk_factory():
    return make_chunk


@pytest.fixture(scope="session", autouse=True)
def isolated_store(tmp_path_factory):
    from src.config.settings import settings

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(settings, "index_root", str(tmp_path_factory.mktemp("unused_index")))
        mp.setattr(settings, "ollama_host", "http://127.0.0.1:19754")
        yield
