"""API-layer tests: auth, readiness, and the SSE contract.

The pipeline is replaced with a fake, so nothing here loads a model or touches
the index — these test the API's own behaviour, not retrieval quality.
"""
from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("TESTING", "1")

import api.main as api_main  # noqa: E402
from src.retrieval.scored import ScoredChunk, ScoreType  # noqa: E402


def _chunk(score: float = 0.9, score_type: ScoreType = ScoreType.CROSS_ENCODER):
    return ScoredChunk(
        text="Policy text about accommodations.",
        metadata={"chunk_id": "c1", "file_name": "policy.txt", "page_number": 2},
        score=score,
        score_type=score_type,
    )


class _FakePipeline:
    """Stands in for RetrievalPipeline without loading any model."""

    def __init__(self, chunks=None, count=1):
        self._chunks = chunks if chunks is not None else [_chunk()]
        self.bm25_index = type("_B", (), {"is_ready": True})()
        self.vector_store = type(
            "_V", (), {"get_collection_count": lambda self: count}
        )()

    def retrieve(self, query, **kwargs):
        return {
            "original_query": query,
            "rewritten_query": query,
            "bm25_results": self._chunks,
            "vector_results": self._chunks,
            "fused_results": self._chunks,
            "reranked_results": self._chunks,
            "final_chunks": self._chunks,
            "confidence": {},
        }


# NOTE: TestClient is deliberately NOT used as a context manager. Entering it
# runs the lifespan, which constructs a real RetrievalPipeline and loads two
# transformer models. Every test here sets `_pipeline` directly instead.
@pytest.fixture
def client(monkeypatch):
    """A client with the pipeline already 'loaded' and auth disabled."""
    monkeypatch.setattr(api_main, "_pipeline", _FakePipeline())
    monkeypatch.setattr(api_main.settings, "api_shared_secret", "")
    return TestClient(api_main.app)


# ── Readiness ────────────────────────────────────────────────────────────────
def test_health_reports_503_until_the_index_is_ready(monkeypatch):
    """A 200 while the index is still loading routes real traffic at an empty
    index; orchestrators read the status code, not the body."""
    monkeypatch.setattr(api_main, "_pipeline", None)
    r = TestClient(api_main.app).get("/health")
    assert r.status_code == 503
    assert r.json()["index_ready"] is False


def test_health_reports_200_when_ready(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["index_ready"] is True


def test_empty_index_is_not_ready(monkeypatch):
    monkeypatch.setattr(api_main, "_pipeline", _FakePipeline(count=0))
    assert TestClient(api_main.app).get("/health").status_code == 503


def test_endpoints_503_instead_of_crashing_before_the_pipeline_loads(monkeypatch):
    """`_pipeline` is typed None with no guard — a request arriving during
    startup used to raise AttributeError and return 500."""
    monkeypatch.setattr(api_main, "_pipeline", None)
    monkeypatch.setattr(api_main.settings, "api_shared_secret", "")
    r = TestClient(api_main.app).post("/search", json={"query": "hi"})
    assert r.status_code == 503


# ── Authentication ───────────────────────────────────────────────────────────
def test_search_rejects_a_missing_api_key(monkeypatch, client):
    monkeypatch.setattr(api_main.settings, "api_shared_secret", "s3cret")
    assert client.post("/search", json={"query": "hi"}).status_code == 401


def test_search_rejects_a_wrong_api_key(monkeypatch, client):
    monkeypatch.setattr(api_main.settings, "api_shared_secret", "s3cret")
    r = client.post("/search", json={"query": "hi"}, headers={"x-api-key": "nope"})
    assert r.status_code == 401


def test_search_accepts_the_right_api_key(monkeypatch, client):
    monkeypatch.setattr(api_main.settings, "api_shared_secret", "s3cret")
    r = client.post("/search", json={"query": "hi"}, headers={"x-api-key": "s3cret"})
    assert r.status_code == 200
    assert r.json()["sources"][0]["file_name"] == "policy.txt"


def test_validate_config_exits_without_a_secret(monkeypatch):
    """Fail closed: an unset secret must stop the process, not open the service."""
    monkeypatch.setattr(api_main.settings, "api_shared_secret", "")
    monkeypatch.delenv("ALLOW_UNAUTHENTICATED", raising=False)
    with pytest.raises(SystemExit) as exc:
        api_main._validate_config()
    assert exc.value.code == 1


def test_validate_config_allows_an_explicit_opt_out(monkeypatch):
    monkeypatch.setattr(api_main.settings, "api_shared_secret", "")
    monkeypatch.setenv("ALLOW_UNAUTHENTICATED", "1")
    api_main._validate_config()  # must not raise


# ── Query validation ─────────────────────────────────────────────────────────
def test_over_length_query_is_rejected(client):
    r = client.post("/search", json={"query": "x" * 5000})
    assert r.status_code == 422


def test_empty_query_is_rejected(client):
    assert client.post("/search", json={"query": ""}).status_code == 422


# ── SSE contract ─────────────────────────────────────────────────────────────
def _events(body: str) -> list[str]:
    return [
        line.split(":", 1)[1].strip()
        for line in body.splitlines()
        if line.startswith("event:")
    ]


def test_chat_refuses_and_still_emits_a_well_formed_stream(client, monkeypatch):
    """A refusal is a normal 200 SSE stream, not an error path."""
    monkeypatch.setattr(api_main, "_pipeline", _FakePipeline([_chunk(score=0.01)]))
    r = client.post("/chat", json={"query": "unanswerable"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    events = _events(r.text)
    assert events == ["status", "status", "sources", "token", "done"]
    assert '"refused": true' in r.text.lower()


def test_chat_does_not_set_x_accel_buffering(client, monkeypatch):
    """There is no nginx in this stack; the header was cargo-culted."""
    monkeypatch.setattr(api_main, "_pipeline", _FakePipeline([_chunk(score=0.01)]))
    r = client.post("/chat", json={"query": "q"})
    assert "x-accel-buffering" not in {k.lower() for k in r.headers}


def test_chat_gates_rrf_scored_chunks_on_the_rrf_scale(client, monkeypatch):
    """End-to-end guard for the bug that refused 100% of queries.

    A perfect RRF score reaching the API must open the gate, even though 0.033 is
    far below the cross-encoder threshold. Generation itself is not exercised —
    the assertion is on the `sources` event the gate emits.
    """
    monkeypatch.setattr(
        api_main, "_pipeline", _FakePipeline([_chunk(score=2 / 61, score_type=ScoreType.RRF)])
    )
    monkeypatch.setattr(api_main, "stream_tokens", lambda q, c: iter(["answer"]))
    r = client.post("/chat", json={"query": "q"})
    assert '"refused": false' in r.text.lower(), (
        "A maximal RRF score was refused — the gate is comparing scales again."
    )


# ── LLM preflight ────────────────────────────────────────────────────────────
def test_preflight_detects_a_configured_but_unpulled_model(monkeypatch):
    """The failure this exists for: retrieval is fine, generation is impossible.

    A model named in settings but never pulled produced a generic
    "Generation failed. Is Ollama running?" on every /chat — while Ollama was
    running perfectly well. Nothing else catches it: the e2e tests stub the LLM,
    and /health only reports index readiness.
    """
    import httpx

    class _Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"models": [{"name": "llama3.1:8b"}, {"name": "qwen2.5-coder:7b"}]}

    monkeypatch.setattr(api_main.settings, "llm_model", "llama3.2:3b")
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _Resp())

    ok, detail = api_main.check_llm_available()
    assert ok is False
    assert "not pulled" in detail
    assert "ollama pull llama3.2:3b" in detail
    assert "llama3.1:8b" in detail  # tells you what you *do* have


def test_preflight_passes_when_the_model_is_present(monkeypatch):
    import httpx

    class _Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"models": [{"name": "llama3.2:3b"}]}

    monkeypatch.setattr(api_main.settings, "llm_model", "llama3.2:3b")
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _Resp())
    ok, detail = api_main.check_llm_available()
    assert ok is True
    assert detail == "llama3.2:3b"


def test_preflight_reports_an_unreachable_ollama_distinctly(monkeypatch):
    """"Ollama is down" and "model missing" need different fixes."""
    import httpx

    def _boom(*a, **k):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(httpx, "get", _boom)
    ok, detail = api_main.check_llm_available()
    assert ok is False
    assert "could not reach Ollama" in detail
