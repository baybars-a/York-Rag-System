from typing import List, Tuple, Dict, Any

from openai import OpenAI

from src.config.settings import settings
from src.prompts.templates import SYSTEM_PROMPT, build_answer_prompt
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Use Ollama's OpenAI-compatible endpoint — no API key required
_client = OpenAI(base_url=f"{settings.ollama_host}/v1", api_key="ollama")

REFUSAL_MESSAGE = (
    "I could not find sufficient evidence in the university policy corpus to answer confidently."
)


def generate_answer(
    query: str,
    chunks: List[Tuple[str, Dict[str, Any], float]],
    confidence_threshold: float | None = None,
) -> Dict[str, Any]:
    threshold = confidence_threshold if confidence_threshold is not None else settings.confidence_threshold

    # ── Strict refusal gate ──────────────────────────────────────────────
    if not chunks:
        return _refusal_response(confidence=0.0)

    top_score = chunks[0][2]
    if top_score < threshold:
        logger.info(
            "Refusal triggered — low confidence",
            extra={"top_score": top_score, "threshold": threshold},
        )
        return _refusal_response(confidence=top_score)

    # ── Generation ───────────────────────────────────────────────────────
    prompt = build_answer_prompt(query, chunks)
    response = _client.chat.completions.create(
        model=settings.llm_model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        temperature=0.1,
        max_tokens=600,
    )
    answer = response.choices[0].message.content.strip()

    sources = [
        {
            "file_name": meta.get("file_name", "unknown"),
            "page_number": meta.get("page_number", "N/A"),
            "chunk_id": meta.get("chunk_id", "unknown"),
            "section_id": meta.get("section_id", ""),
            "score": round(score, 4),
            "text_preview": doc[:300] + ("…" if len(doc) > 300 else ""),
        }
        for doc, meta, score in chunks
    ]

    logger.info(
        "Answer generated",
        extra={"query": query, "num_sources": len(sources), "top_score": top_score},
    )
    return {
        "answer": answer,
        "refused": False,
        "sources": sources,
        "confidence": top_score,
    }


def _refusal_response(confidence: float) -> Dict[str, Any]:
    return {
        "answer": REFUSAL_MESSAGE,
        "refused": True,
        "sources": [],
        "confidence": confidence,
    }
