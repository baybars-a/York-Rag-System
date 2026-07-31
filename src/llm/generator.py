from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any

from openai import OpenAI

from src.config.settings import settings
from src.prompts.templates import SYSTEM_PROMPT, build_answer_prompt
from src.retrieval.scored import ScoredChunk, ScoreType
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Use Ollama's OpenAI-compatible endpoint — no API key required
_client = OpenAI(base_url=f"{settings.ollama_host}/v1", api_key="ollama")

REFUSAL_MESSAGE = (
    "I could not find sufficient evidence in the university policy corpus to answer confidently."
)


def sanitize_query(query: str) -> str:
    """Trim and length-cap the query (basic DoS / abuse guard)."""
    query = query.strip()
    if len(query) > settings.max_query_chars:
        logger.warning("Query too long, truncating", extra={"length": len(query)})
        query = query[: settings.max_query_chars]
    return query


def gate_threshold_for(score_type: ScoreType) -> float:
    """The refusal threshold that is meaningful on this score's scale.

    Cross-encoder and cosine scores live in [0, 1]; RRF scores top out at
    2/(rrf_k + 1) ≈ 0.033. Comparing an RRF score against `confidence_threshold`
    (0.3) refuses every query, which is exactly what happened when the adaptive
    and skip-reranker paths were enabled.
    """
    if score_type == ScoreType.RRF:
        return settings.rrf_gate_threshold
    return settings.confidence_threshold


def gate_decision(
    chunks: Sequence[ScoredChunk],
    confidence: float | None = None,
    confidence_threshold: float | None = None,
) -> tuple[bool, float]:
    """Single source of truth for the refusal gate.

    Returns (refused, confidence_value). `confidence` overrides the default
    signal (top chunk relevance) with a caller-supplied score; when it is
    supplied, `confidence_threshold` must be on the same scale.
    """
    if not chunks:
        return True, 0.0

    top = chunks[0]
    if confidence is not None:
        value = float(confidence)
        threshold = (
            confidence_threshold
            if confidence_threshold is not None
            else settings.confidence_threshold
        )
    else:
        value = float(top.score)
        threshold = (
            confidence_threshold
            if confidence_threshold is not None
            else gate_threshold_for(top.score_type)
        )
    return (value < threshold), value


def build_sources(
    chunks: Sequence[ScoredChunk], min_score: float | None = None
) -> list[dict[str, Any]]:
    """Serialise chunks into the source records the UI and API consume.

    Chunks scoring below `min_display_source_score` are dropped. They are still
    in the LLM's context — this is only about what the UI claims the answer is
    grounded in, and "Grounded · 6 sources" where four scored 0.000 is a claim
    the system cannot support. The top chunk is always kept so a non-refused
    answer never renders with zero citations.
    """
    floor = min_score if min_score is not None else settings.min_display_source_score
    kept = [c for c in chunks if c.score >= floor]
    if not kept and chunks:
        kept = [chunks[0]]
    chunks = kept
    return [
        {
            "file_name": c.metadata.get("file_name") or "unknown",
            # `or` (not a .get default) so an empty string also falls back.
            "page_number": c.metadata.get("page_number") or "N/A",
            "chunk_id": c.chunk_id or "unknown",
            "section_id": c.metadata.get("section_id", ""),
            "score": round(c.score, 4),
            "score_type": c.score_type.value,
            "text_preview": c.text[:300] + ("…" if len(c.text) > 300 else ""),
        }
        for c in chunks
    ]


def reconcile_refusal(
    gate_refused: bool, llm_output: str
) -> tuple[bool, str, str]:
    """Reconcile the gate's decision with the model's own.

    The gate can open while the model still decides the context is insufficient
    and emits the refusal message. Reporting that as a grounded answer is a lie,
    so the model's refusal is respected too.

    Returns (refused, answer, decided_by).
    """
    if gate_refused:
        return True, REFUSAL_MESSAGE, "gate"
    if REFUSAL_MESSAGE.lower() in llm_output.lower():
        return True, llm_output, "model"
    return False, llm_output, "model"


def _llm_messages(query: str, chunks: Sequence[ScoredChunk]) -> list[Any]:
    # `list[Any]`: the SDK wants its own TypedDict union here, and spelling that
    # out buys nothing over the two literal roles we ever send.
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_answer_prompt(query, chunks)},
    ]


def generate_answer(
    query: str,
    chunks: Sequence[ScoredChunk],
    confidence_threshold: float | None = None,
    confidence: float | None = None,
) -> dict[str, Any]:
    """Answer from retrieved chunks, refusing below the confidence threshold.

    `confidence` lets the caller supply the gate signal explicitly (e.g. a
    multi-signal score from the pipeline); when omitted it defaults to the top
    chunk's score, compared against the threshold for that score's scale.
    """
    query = sanitize_query(query)
    refused, value = gate_decision(chunks, confidence, confidence_threshold)
    if refused:
        logger.info("Refusal triggered — low confidence", extra={"confidence": value})
        return _refusal_response(confidence=value, decided_by="gate")

    response = _client.chat.completions.create(
        model=settings.llm_model,
        messages=_llm_messages(query, chunks),
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_tokens,
    )
    raw_answer = (response.choices[0].message.content or "").strip()

    refused, answer, decided_by = reconcile_refusal(False, raw_answer)
    if refused:
        logger.info("Model refused despite an open gate", extra={"confidence": value})
        return _refusal_response(confidence=value, decided_by=decided_by, answer=answer)

    sources = build_sources(chunks)
    logger.info("Answer generated", extra={"query": query, "num_sources": len(sources)})
    return {
        "answer": answer,
        "refused": False,
        "sources": sources,
        "confidence": value,
        "decided_by": decided_by,
    }


def stream_tokens(query: str, chunks: Sequence[ScoredChunk]) -> Iterator[str]:
    """Yield answer text deltas from the LLM (no gating — the caller gates first).

    Used by the streaming API endpoint. Assumes chunks passed the gate."""
    query = sanitize_query(query)
    stream = _client.chat.completions.create(
        model=settings.llm_model,
        messages=_llm_messages(query, chunks),
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_tokens,
        stream=True,
    )
    for event in stream:  # type: ignore[union-attr]
        delta = event.choices[0].delta.content if event.choices else None
        if delta:
            yield delta


def _refusal_response(
    confidence: float, decided_by: str, answer: str = REFUSAL_MESSAGE
) -> dict[str, Any]:
    return {
        "answer": answer,
        "refused": True,
        "sources": [],
        "confidence": confidence,
        "decided_by": decided_by,
    }
