#!/usr/bin/env python3
"""
Generate a large in-scope eval set with the local LLM, verified without a second
LLM call.

Why this exists
---------------
The hand-written set is 36 questions. At that size a 95% interval on a rate is
~±16 points, so the differences this project actually cares about — hybrid vs
dense-only, reranker vs no reranker, both in the 0-5 point range — are
indistinguishable from noise. No amount of careful analysis fixes that; only more
labelled queries do.

How the questions are verified
------------------------------
The model is asked for a question *and* a verbatim span from the source that
answers it. The span is then checked by exact string match against the document.
This is deterministic, costs no inference, and rejects the dominant failure mode
(a plausible-sounding question the document does not actually answer). It is
strictly stronger than asking a second LLM "is this answerable?", which is itself
unreliable and doubles the cost.

Three filters run on every candidate:

  1. SPAN     the quoted span must appear verbatim in the source document
  2. OVERLAP  the question's content words must NOT overlap the source too
              heavily — a question that reuses the policy's vocabulary is a
              lexical giveaway that flatters BM25 and would contaminate exactly
              the ablation this set is being built to settle
  3. SHAPE    a real question, reasonable length, not a meta-question about
              "the document" / "the excerpt"

What this set is NOT
--------------------
It is not human-verified. Span-matching proves the document contains the quoted
text and that the model believed it answers the question; it does not prove a
human would agree the question is well-posed. The 36 hand-written questions
remain the higher-trust subset and are reported separately. See docs/EVALUATION.md.

Usage:
    python -m scripts.generate_eval_set_v2 --n-per-doc 3 --max-docs 80
    python -m scripts.generate_eval_set_v2 --resume        # continue a partial run
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

from dotenv import load_dotenv
from openai import OpenAI

from src.config.settings import settings
from src.ingestion.document_loader import load_documents
from src.utils.logger import get_logger

load_dotenv()

logger = get_logger("generate_eval_set")

_client = OpenAI(base_url=f"{settings.ollama_host}/v1", api_key="ollama")

DEFAULT_OUT = "runs/v2/generated_questions.jsonl"

# A question sharing more than this fraction of its content words with the source
# is a lexical giveaway rather than a realistic user query.
MAX_LEXICAL_OVERLAP = 0.55
MIN_QUESTION_CHARS = 25
MAX_QUESTION_CHARS = 240
MIN_SPAN_CHARS = 40
# Characters of each document shown to the model. Prompt evaluation is the
# dominant cost on CPU, so this is kept tight.
EXCERPT_CHARS = 2600

_STOPWORDS = frozenset(
    """
a an the and or but if then than that this these those of in on at to for from by
with without into over under is are was were be been being do does did doing have
has had having i you he she it we they what which who whom when where why how can
could should would may might must shall will do not no nor so such as about any
all each both more most other some only own same too very s t just don now
""".split()
)

_PROMPT = """\
You are helping build an evaluation set for a university policy search system.

Below is an excerpt from ONE policy document. Write {n} distinct questions that a
real student or staff member might type into a search box, where the answer is
contained in this excerpt.

CRITICAL RULES:
1. Write the question the way an ordinary person would ask it, using EVERYDAY
   words. Do NOT reuse the document's technical or formal vocabulary. If the
   document says "academic accommodation for students with disabilities", a
   person would ask "can I get extra time on exams if I have ADHD?".
2. The question must be answerable from this excerpt alone.
3. Never refer to "the document", "the excerpt", "this policy", "the above", or
   "Section X". The person asking has not seen the text.
4. For each question, quote a span from the excerpt, COPIED EXACTLY character for
   character, that answers it. At least {min_span} characters.

Return ONLY a JSON array, no prose, no markdown fence:
[{{"question": "...", "quote": "..."}}]

EXCERPT:
{excerpt}
"""


def _content_words(text: str) -> set[str]:
    words = re.findall(r"[a-z]{3,}", text.lower())
    return {w for w in words if w not in _STOPWORDS}


def lexical_overlap(question: str, source: str) -> float:
    """Fraction of the question's content words that also occur in the source.

    1.0 means every meaningful word in the question is lifted from the document —
    a query BM25 will trivially match. Low values mean genuine paraphrase.
    """
    q = _content_words(question)
    if not q:
        return 1.0
    return len(q & _content_words(source)) / len(q)


def _normalise(text: str) -> str:
    """Collapse whitespace so a quote that differs only in wrapping still matches."""
    return re.sub(r"\s+", " ", text).strip().lower()


def _extract_json_array(raw: str) -> list[dict]:
    """Pull the first JSON array out of a model response."""
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.MULTILINE).strip()
    start, end = raw.find("["), raw.rfind("]")
    if start == -1 or end == -1 or end < start:
        return []
    try:
        parsed = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return []
    return [p for p in parsed if isinstance(p, dict)] if isinstance(parsed, list) else []


def _reject_reason(item: dict, source_text: str) -> str | None:
    """None when the candidate passes every filter, else the failing filter."""
    question = str(item.get("question", "")).strip()
    quote = str(item.get("quote", "")).strip()

    if not (MIN_QUESTION_CHARS <= len(question) <= MAX_QUESTION_CHARS):
        return "SHAPE:length"
    if "?" not in question:
        return "SHAPE:not_a_question"
    if re.search(
        r"\b(this|the)\s+(document|excerpt|policy|passage|text|above|section)\b",
        question,
        re.IGNORECASE,
    ):
        return "SHAPE:meta_question"
    if len(quote) < MIN_SPAN_CHARS:
        return "SPAN:too_short"
    # The decisive check: the model must have copied real text, not invented it.
    if quote not in source_text:
        return "SPAN:not_verbatim"
    if lexical_overlap(question, source_text) > MAX_LEXICAL_OVERLAP:
        return "OVERLAP:too_lexical"
    return None


def _generate_for_document(doc_text: str, n: int, model: str, timeout: float) -> list[dict]:
    excerpt = doc_text[:EXCERPT_CHARS]
    resp = _client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "user",
                "content": _PROMPT.format(n=n, excerpt=excerpt, min_span=MIN_SPAN_CHARS),
            }
        ],
        temperature=0.8,  # some diversity; questions are filtered afterwards
        max_tokens=110 * n,
        timeout=timeout,
    )
    return _extract_json_array(resp.choices[0].message.content or "")


def _already_done(out_path: str) -> set[str]:
    """Source files already present in the output, so a run can resume."""
    done: set[str] = set()
    if not os.path.exists(out_path):
        return done
    with open(out_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                done.add(json.loads(line)["source_files"][0])
            except (json.JSONDecodeError, KeyError, IndexError):
                continue
    return done


def main(
    n_per_doc: int,
    max_docs: int | None,
    out_path: str,
    model: str,
    min_chars: int,
    timeout: float,
) -> None:
    documents = load_documents(settings.docs_path)
    if not documents:
        logger.error("No documents found.")
        sys.exit(1)

    # One entry per source file: concatenate a PDF's pages so the excerpt is
    # representative rather than whatever happened to land on page 1.
    by_file: dict[str, str] = {}
    for d in documents:
        name = d.metadata.get("file_name", "")
        by_file[name] = by_file.get(name, "") + "\n" + d.page_content

    candidates = {k: v for k, v in by_file.items() if len(v) >= min_chars}
    done = _already_done(out_path)
    todo = sorted(k for k in candidates if k not in done)
    if max_docs:
        todo = todo[:max_docs]

    logger.info(
        f"{len(by_file)} source files, {len(candidates)} long enough, "
        f"{len(done)} already done -> {len(todo)} to process"
    )

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    seq = len(done) * n_per_doc
    kept = 0
    rejects: dict[str, int] = {}
    t_start = time.perf_counter()

    for i, fname in enumerate(todo, 1):
        source_text = candidates[fname]
        try:
            items = _generate_for_document(source_text, n_per_doc, model, timeout)
        except Exception as exc:
            logger.warning(f"{fname}: generation failed ({exc})")
            continue

        accepted = []
        for item in items:
            reason = _reject_reason(item, source_text)
            if reason:
                rejects[reason] = rejects.get(reason, 0) + 1
                continue
            seq += 1
            accepted.append(
                {
                    "id": f"gen{seq:04d}",
                    "in_scope": True,
                    "question": str(item["question"]).strip(),
                    "source_files": [fname],
                    "quote": item["quote"].strip(),
                    "start": source_text.index(item["quote"].strip()),
                    "end": source_text.index(item["quote"].strip()) + len(item["quote"].strip()),
                    "coordinate_space": "extracted pages, each prefixed by a newline",
                    "provenance": "generated",
                    "review": "verbatim only, requires adjudication",
                    "overlap": round(lexical_overlap(str(item["question"]), source_text), 3),
                }
            )

        # Append immediately so an interrupted run keeps everything earned so far.
        if accepted:
            with open(out_path, "a", encoding="utf-8") as f:
                for row in accepted:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
            kept += len(accepted)

        elapsed = time.perf_counter() - t_start
        rate = elapsed / i
        logger.info(
            f"[{i}/{len(todo)}] {fname}: kept {len(accepted)}/{len(items)} "
            f"(total {kept}) — {rate:.0f}s/doc, ~{rate * (len(todo) - i) / 60:.0f} min left"
        )

    logger.info(f"Kept {kept} questions -> {out_path}")
    if rejects:
        logger.info(f"Rejected by filter: {dict(sorted(rejects.items()))}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="LLM-generate a verified eval set")
    p.add_argument("--n-per-doc", type=int, default=3)
    p.add_argument("--max-docs", type=int, default=None)
    p.add_argument("--out", default=DEFAULT_OUT)
    p.add_argument("--model", default=os.environ.get("EVALGEN_MODEL", settings.llm_model))
    p.add_argument("--min-chars", type=int, default=1500)
    p.add_argument("--timeout", type=float, default=900.0)
    args = p.parse_args()
    main(args.n_per_doc, args.max_docs, args.out, args.model, args.min_chars, args.timeout)
