"""
Generates synthetic QA pairs for RAGAS evaluation.
Mix of: direct lookup, multi-hop policy, adversarial, out-of-scope.
"""
import json
import random
from typing import List, Dict, Any

from openai import OpenAI

from src.config.settings import settings
from src.utils.logger import get_logger

logger = get_logger(__name__)
_client = OpenAI(api_key=settings.openai_api_key)

_GEN_PROMPT = """\
You are creating evaluation questions for a university policy RAG system.
Given the following document excerpt, generate {n} question-answer pairs.

Include a mix of:
- Direct fact lookup ("What is the minimum GPA requirement for...")
- Multi-hop ("If a student fails X and also has Y, what happens?")
- Adversarial (questions slightly outside the text but related)

Return a JSON array: [{{"question": "...", "ground_truth": "..."}}, ...]

EXCERPT:
{excerpt}

JSON:"""


def generate_qa_pairs(
    chunks: List[Any], n_per_chunk: int = 2, max_chunks: int = 30
) -> List[Dict[str, str]]:
    sampled = random.sample(chunks, min(max_chunks, len(chunks)))
    pairs: List[Dict[str, str]] = []

    for chunk in sampled:
        text = chunk[0] if isinstance(chunk, tuple) else chunk.page_content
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
                response_format={"type": "json_object"},
            )
            content = resp.choices[0].message.content
            parsed = json.loads(content)
            # Handle both {"pairs": [...]} and [...]
            if isinstance(parsed, list):
                pairs.extend(parsed)
            elif isinstance(parsed, dict):
                for v in parsed.values():
                    if isinstance(v, list):
                        pairs.extend(v)
                        break
        except Exception as exc:
            logger.warning(f"QA generation failed for chunk: {exc}")

    # Append out-of-scope adversarial questions
    oos = [
        {"question": "What is the weather forecast for campus tomorrow?", "ground_truth": ""},
        {"question": "Who won the football championship last year?", "ground_truth": ""},
        {"question": "How do I reset my Netflix password?", "ground_truth": ""},
    ]
    pairs.extend(oos)
    logger.info(f"Generated {len(pairs)} QA pairs")
    return pairs
