"""
Generates synthetic QA pairs for RAGAS evaluation.
Mix of: direct lookup, multi-hop policy, adversarial, out-of-scope.
"""
from __future__ import annotations

import json
import random
from typing import Any

from openai import OpenAI

from src.config.settings import settings
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Uses Ollama's OpenAI-compatible endpoint — no API key required
_client = OpenAI(base_url=f"{settings.ollama_host}/v1", api_key="ollama")

_GEN_PROMPT = """\
You are creating evaluation questions for a university policy RAG system.
Given the following document excerpt, generate {n} question-answer pairs.

Include a mix of:
- Direct fact lookup ("What is the minimum GPA requirement for...")
- Multi-hop ("If a student fails X and also has Y, what happens?")
- Adversarial (questions slightly outside the text but related)

Respond with ONLY a valid JSON array, no explanation. Example format:
[{{"question": "...", "ground_truth": "..."}}, {{"question": "...", "ground_truth": "..."}}]

EXCERPT:
{excerpt}

JSON array:"""


def _parse_json_pairs(content: str) -> list[dict[str, str]]:
    """Robustly parse JSON from model output that may contain extra text."""
    content = content.strip()
    # Find the first [ and last ] to isolate the array
    start = content.find("[")
    end = content.rfind("]")
    if start == -1 or end == -1:
        return []
    try:
        parsed = json.loads(content[start : end + 1])
        if isinstance(parsed, list):
            return [p for p in parsed if isinstance(p, dict) and "question" in p]
    except json.JSONDecodeError:
        pass
    return []


def generate_qa_pairs(
    chunks: list[Any], n_per_chunk: int = 2, max_chunks: int = 30
) -> list[dict[str, str]]:
    sampled = random.sample(chunks, min(max_chunks, len(chunks)))
    pairs: list[dict[str, str]] = []

    for chunk in sampled:
        # ScoredChunk carries `.text`; a raw ingestion Chunk carries `.page_content`.
        text = getattr(chunk, "text", None) or chunk.page_content
        try:
            resp = _client.chat.completions.create(
                model=settings.llm_model,
                messages=[
                    {
                        "role": "user",
                        "content": _GEN_PROMPT.format(n=n_per_chunk, excerpt=text[:1500]),
                    }
                ],
                temperature=0.7,
                max_tokens=600,
            )
            content = resp.choices[0].message.content or ""
            extracted = _parse_json_pairs(content)
            pairs.extend(extracted)
        except Exception as exc:
            logger.warning(f"QA generation failed for chunk: {exc}")

    # Hardcoded out-of-scope queries for refusal testing
    pairs.extend([
        {"question": "What is the weather forecast for campus tomorrow?", "ground_truth": ""},
        {"question": "Who won the football championship last year?", "ground_truth": ""},
        {"question": "How do I reset my Netflix password?", "ground_truth": ""},
    ])

    logger.info(f"Generated {len(pairs)} QA pairs")
    return pairs
