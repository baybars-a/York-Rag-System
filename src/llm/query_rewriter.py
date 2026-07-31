from __future__ import annotations

from openai import OpenAI

from src.config.settings import settings
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Use Ollama's OpenAI-compatible endpoint — no API key required
_client = OpenAI(base_url=f"{settings.ollama_host}/v1", api_key="ollama")

_REWRITE_PROMPT = """\
You are a search query optimizer for a university policy document retrieval system.

Rewrite the user's query to maximise recall from policy documents.
Rules:
- Use precise policy terminology
- Stay faithful to the original intent — do NOT add facts
- Output ONLY the rewritten query, no explanation

Original: {query}
Rewritten:"""


def rewrite_query(query: str) -> str:
    try:
        resp = _client.chat.completions.create(
            model=settings.llm_model,
            messages=[{"role": "user", "content": _REWRITE_PROMPT.format(query=query)}],
            temperature=0.0,
            max_tokens=120,
        )
        # `content` is Optional in the OpenAI schema; a refusal or empty
        # completion would otherwise raise AttributeError here.
        rewritten = (resp.choices[0].message.content or "").strip()
        if not rewritten:
            logger.warning("Query rewriting returned nothing, using original query")
            return query
        logger.info("Query rewritten", extra={"original": query, "rewritten": rewritten})
        return rewritten
    except Exception as exc:
        logger.warning(f"Query rewriting failed ({exc}), using original query")
        return query
