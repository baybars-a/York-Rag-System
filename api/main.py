"""
UniQ API — a thin FastAPI layer over the retrieval pipeline.

The Next.js frontend talks to this. Endpoints:

    GET  /health          liveness + index readiness (503 until ready)
    POST /search          retrieve only (ranked sources, no LLM)
    POST /chat            SSE stream: retrieval choreography → sources → answer tokens

The heavy pipeline (embedding + cross-encoder models, indexes) loads once on
startup. /chat streams Server-Sent Events so the UI can show the 3-stage
retrieval status and render the answer token-by-token.

Run:
    python -m api.main            # binds 127.0.0.1 by default
    python -m uvicorn api.main:app --reload --port 8000
"""
from __future__ import annotations

import json
import os
import secrets
import sys
import threading
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from starlette.concurrency import iterate_in_threadpool

from src.config.settings import settings
from src.llm.generator import (
    REFUSAL_MESSAGE,
    build_sources,
    gate_decision,
    stream_tokens,
)
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Cap on concurrent inference calls. The embedding, cross-encoder and Ollama
# models are single shared instances; without this, N concurrent requests each
# get a slice of the same CPU and every one of them times out.
_MAX_CONCURRENT_INFERENCE = int(os.environ.get("MAX_CONCURRENT_INFERENCE", "2"))
_INFERENCE_TIMEOUT_SECONDS = 30.0
_model_semaphore = threading.Semaphore(_MAX_CONCURRENT_INFERENCE)


def _validate_config() -> None:
    """Fail closed on a missing shared secret.

    Returning early from the auth dependency when no secret is configured made
    every endpoint public the moment the environment variable was forgotten — a
    deployment mistake that produced no error, just an open service.
    """
    if settings.api_shared_secret:
        return
    if os.environ.get("ALLOW_UNAUTHENTICATED", "").lower() in ("1", "true", "yes"):
        logger.warning(
            "API_SHARED_SECRET is empty and ALLOW_UNAUTHENTICATED is set. "
            "All endpoints are publicly accessible — do not do this in production."
        )
        return
    logger.error(
        "FATAL: API_SHARED_SECRET is not set. Set it, or export "
        "ALLOW_UNAUTHENTICATED=1 for local development."
    )
    sys.exit(1)


# Validated at import so a misconfigured process never reaches the serving loop.
# TESTING=1 keeps the module importable in unit tests.
if not os.environ.get("TESTING"):
    _validate_config()


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """Reject callers that don't present the shared secret (timing-safe)."""
    secret = settings.api_shared_secret
    if not secret:
        # Only reachable when ALLOW_UNAUTHENTICATED was set at startup.
        return
    if not x_api_key or not secrets.compare_digest(x_api_key, secret):
        raise HTTPException(status_code=401, detail="Unauthorized")


# Loaded once on startup. Kept module-global for reuse across requests.
_pipeline = None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    global _pipeline
    from src.retrieval.pipeline import RetrievalPipeline

    logger.info("Loading retrieval pipeline…")
    _pipeline = RetrievalPipeline()
    logger.info("Pipeline ready")

    # Warn, don't exit: /search works without an LLM, and a transient Ollama
    # outage should not stop the service from booting. But say it plainly at
    # startup rather than letting every /chat fail with a generic message.
    ok, detail = check_llm_available()
    if ok:
        logger.info(f"LLM available: {detail}")
    else:
        logger.warning(f"LLM preflight failed — /chat will not work: {detail}")

    yield


app = FastAPI(
    title="UniQ RAG service (internal)", version="1.0.0", lifespan=lifespan
)

# No CORS: this service is called server-to-server by the Next.js backend, never
# by a browser. It sits behind the Next.js trust boundary and binds to localhost
# by default (see __main__ below).


def get_pipeline():
    """The pipeline, or a 503 while it is still loading."""
    if _pipeline is None:
        raise HTTPException(
            status_code=503, detail="Service not ready — index still loading"
        )
    return _pipeline


def _index_ready() -> bool:
    return (
        _pipeline is not None
        and _pipeline.bm25_index.is_ready
        and _pipeline.vector_store.get_collection_count() > 0
    )


def check_llm_available() -> tuple[bool, str]:
    """Is the *configured* model actually pulled?

    Retrieval readiness says nothing about generation. With the model missing,
    every request retrieves correctly, passes the gate, and then dies at the
    generation call — surfacing as a generic "Generation failed. Is Ollama
    running?" when Ollama is running perfectly well and simply does not have
    `settings.llm_model`. Naming the real cause here saves that hunt.
    """
    import httpx

    want = settings.llm_model
    try:
        resp = httpx.get(f"{settings.ollama_host}/api/tags", timeout=5.0)
        resp.raise_for_status()
        available = {m.get("name", "") for m in resp.json().get("models", [])}
    except Exception as exc:
        return False, f"could not reach Ollama at {settings.ollama_host}: {exc}"

    if want in available:
        return True, want
    # Ollama reports "name:tag"; accept a bare name matching a single tag.
    if any(a.split(":")[0] == want.split(":")[0] for a in available):
        near = sorted(a for a in available if a.split(":")[0] == want.split(":")[0])
        return False, f"LLM_MODEL='{want}' is not pulled; similar tags present: {near}"
    return False, (
        f"LLM_MODEL='{want}' is not pulled. Run `ollama pull {want}`. "
        f"Available: {sorted(available)}"
    )


def _retrieve_with_limit(pipeline, query: str, **kwargs) -> dict:
    """Run retrieval under the shared-model concurrency cap."""
    if not _model_semaphore.acquire(timeout=_INFERENCE_TIMEOUT_SECONDS):
        raise HTTPException(status_code=503, detail="Server at capacity — try again")
    try:
        return pipeline.retrieve(query, **kwargs)
    finally:
        _model_semaphore.release()


# ── Schemas ──────────────────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    query: str = Field(min_length=1, max_length=settings.max_query_chars)
    rewrite: bool = False


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=settings.max_query_chars)
    top_k: int = Field(default=6, ge=1, le=20)


# ── Endpoints ────────────────────────────────────────────────────────────────
@app.get("/health")
def health() -> JSONResponse:
    """503 until the index is loaded, so orchestrators don't route traffic early.

    `llm_available` is reported but deliberately does NOT affect the status code:
    /search is fully functional without a generation model, and flapping the
    health check on a transient Ollama outage would take the whole service out of
    rotation for a dependency half its endpoints don't need.
    """
    ready = _index_ready()
    llm_ok, llm_detail = check_llm_available()
    return JSONResponse(
        {
            "status": "ok" if ready else "loading",
            "index_ready": ready,
            "model": settings.llm_model,
            "llm_available": llm_ok,
            "llm_detail": llm_detail,
        },
        status_code=200 if ready else 503,
    )


@app.post("/search", dependencies=[Depends(require_api_key)])
def search(req: SearchRequest) -> dict:
    """Retrieve only — ranked sources with per-stage provenance, no LLM call."""
    from src.retrieval import confidence as conf

    pipeline = get_pipeline()
    res = _retrieve_with_limit(
        pipeline, req.query, use_rewriting=False, top_k_rerank=req.top_k
    )
    return {
        "query": req.query,
        "sources": build_sources(res["final_chunks"]),
        "confidence": res.get("confidence", {}),
        "explain": conf.explain_retrieval(res),
    }


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _chat_events(query: str, rewrite: bool) -> Iterator[str]:
    """Sync generator driving the SSE stream (run in a threadpool).

    Closing this generator — which happens when the client disconnects — stops
    the loop below, which closes the LLM stream and aborts generation.
    """
    pipeline = get_pipeline()
    yield _sse("status", {"stage": "searching"})
    res = _retrieve_with_limit(pipeline, query, use_rewriting=rewrite)
    chunks = res["final_chunks"]

    yield _sse("status", {"stage": "ranking"})
    refused, conf_value = gate_decision(chunks)
    sources: list[dict] = [] if refused else build_sources(chunks)
    yield _sse(
        "sources", {"refused": refused, "confidence": conf_value, "sources": sources}
    )

    if refused:
        yield _sse("token", {"text": REFUSAL_MESSAGE})
        yield _sse("done", {"refused": True})
        return

    yield _sse("status", {"stage": "generating"})
    try:
        for delta in stream_tokens(query, chunks):
            yield _sse("token", {"text": delta})
    except Exception:  # surface LLM/Ollama errors to the client stream
        logger.exception("Generation failed")
        yield _sse("error", {"message": "Generation failed. Is Ollama running?"})
        return
    yield _sse("done", {"refused": False})


async def _chat_stream(request: Request, query: str, rewrite: bool) -> AsyncIterator[str]:
    """Forward SSE events, stopping as soon as the client goes away.

    Without this check a client that aborts mid-answer leaves the LLM generating
    to completion, holding a slot in the inference semaphore for nothing.
    """
    async for event in iterate_in_threadpool(_chat_events(query, rewrite)):
        if await request.is_disconnected():
            logger.info("Client disconnected — stopping generation")
            return
        yield event


@app.post("/chat", dependencies=[Depends(require_api_key)])
async def chat(req: ChatRequest, request: Request) -> StreamingResponse:
    return StreamingResponse(
        _chat_stream(request, req.query, req.rewrite),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )


if __name__ == "__main__":
    import uvicorn

    # Bind to loopback by default: this is an internal service, and 0.0.0.0 would
    # expose an unauthenticated-by-default RAG endpoint to the whole network.
    uvicorn.run(app, host=settings.api_host, port=settings.api_port)
