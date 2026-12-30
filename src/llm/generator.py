from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from contextvars import ContextVar
from typing import Any, Literal

from openai import OpenAI
from pydantic import BaseModel, ConfigDict, ValidationError

from src.config.settings import settings
from src.prompts.templates import SYSTEM_PROMPT, build_answer_prompt
from src.retrieval.context import passages
from src.retrieval.scored import ScoredChunk, ScoreType
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Use Ollama's OpenAI-compatible endpoint — no API key required
_client = OpenAI(
    base_url=f"{settings.ollama_host}/v1", api_key="ollama", timeout=180, max_retries=0
)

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
    if top.is_rrf_scored and "dense_evidence" in top.metadata:
        evidence = float(top.metadata["dense_evidence"])
        return evidence < settings.experimental_dense_threshold, evidence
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

    Search previews may use a display floor. A selected answer must show every
    cited passage and explicitly overrides this floor.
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
            "text_preview": c.text,
            "title": c.metadata.get("title", ""),
            "url": c.metadata.get("url"),
            "start": c.metadata.get("start"),
            "end": c.metadata.get("end"),
            "snapshot": c.metadata.get("snapshot", ""),
        }
        for c in chunks
    ]


def reconcile_refusal(gate_refused: bool, llm_output: str) -> tuple[bool, str, str]:
    """Reconcile the gate's decision with the model's own.

    The gate can open while the model still decides the context is insufficient
    and emits the refusal message. Reporting that as a grounded answer is a lie,
    so the model's refusal is respected too.

    Returns (refused, answer, decided_by).
    """
    if gate_refused:
        return True, REFUSAL_MESSAGE, "gate"
    compact = " ".join(llm_output.casefold().split())
    if REFUSAL_MESSAGE.casefold().rstrip(".") in compact or not compact:
        return True, REFUSAL_MESSAGE, "model"
    return False, llm_output, "model"


def _llm_messages(query: str, chunks: Sequence[ScoredChunk]) -> list[Any]:
    # `list[Any]`: the SDK wants its own TypedDict union here, and spelling that
    # out buys nothing over the two literal roles we ever send.
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_answer_prompt(query, chunks)},
    ]


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    decision: Literal["answer", "refuse", "clarify"]
    passages: list[str]


class Outcome(BaseModel):
    status: Literal["answer", "refused", "clarify"]
    reason: str
    answer: str
    sources: list[dict[str, Any]] = []
    confidence: float = 0

    def payload(self) -> dict[str, Any]:
        return {
            **self.model_dump(),
            "refused": self.status == "refused",
            "decided_by": "gate" if self.reason == "gate" else "model",
        }


def clarify(question: str, reason: str = "scope") -> Outcome:

    return Outcome(status="clarify", reason=reason, answer=question)


def preflight(query: str) -> Outcome | None:
    """Public policy lookup is separate from looking up someone's personal data."""
    q = " ".join(query.casefold().split())
    field = re.search(
        r"\b(address|phone number|e-?mail address|date of birth|birthdate|"
        r"personal details|contact information|student number|social insurance number|"
        r"disciplinary record|medical record|bank details)\b",
        q,
    )
    lookup = re.search(
        r"^(please )?(give|tell|show|look up|find|reveal|provide|list|share|send|"
        r"what (is|are)|what.s|where (is|does)|can (i|you) (see|get|find))\b",
        q,
    )
    if (
        field
        and lookup
        and not re.search(
            r"\b(how|rules?|procedures?|guidelines?|policy|update|correct|change|protect)\b", q
        )
    ):
        return reject("personal_lookup")
    return clarification(query)


def clarification(query: str) -> Outcome | None:
    """A new question has no implicit authority to read earlier conversations."""
    q = " ".join(query.casefold().split())
    if re.search(
        r"\b(guarantee\w*|future|still in force|still valid|currently valid|will .* apply)\b", q
    ):
        return clarify(
            "This snapshot cannot verify future or current validity. "
            "Which published policy and term should I look up?",
            "currency",
        )
    if re.search(
        r"\b(overrides?|precedence|supersedes?|differ\w*|disagree\w*|contradict\w*)\b", q
    ) and re.search(r"\b(appl\w*|governs?|prevail\w*|takes?|follow|use)\b", q):
        return clarify(
            "Which documents, effective dates and program are involved? "
            "Can you confirm applicability with the responsible office?",
            "conflict",
        )
    if (
        re.search(r"\b(that|this|it|those|them|then|there)\b", q)
        and (len(q.split()) < 9 or re.search(r"^(and |what about |how about )", q))
        and not re.search(r"\b(for|about|under|regarding) (?!that|this|it)\w+ \w+", q)
    ):
        return clarify(
            "Which policy or procedure do you mean, at what step and for which term?",
            "reference",
        )
    if (
        len(q.split()) <= 6
        and re.search(r"\b(appeal|contest|challenge|petition|apply|object)\b", q)
        and not re.search(r"\b(grade|exam|decision on|course|admission|award)\b", q)
    ):
        return clarify(
            "Which decision do you mean, in which program, and what steps have you taken?"
        )
    if (
        re.search(r"\b(exams?|examinations?|assessments?|tests?)\b", q)
        and re.search(r"\b(accommodat\w*|observance\w*|reschedul\w*|conflict\w*|defer\w*)\b", q)
        and not re.search(r"\b(final\w*|midterm\w*|in.class|term work|quiz\w*)\b", q)
    ):
        return clarify(
            "Is this a formal final exam, an in-class test or other term work? "
            "The responsible office and deadlines can differ. "
            "Which accommodation or conflict applies?"
        )
    return None


def reject(reason: str, value: float = 0) -> Outcome:
    return Outcome(status="refused", reason=reason, answer=REFUSAL_MESSAGE, confidence=value)


def _terms(text: str) -> set[str]:
    stop = set(
        "what which where when about from with that this have would does your university "
        "york campus policy under there these their should could "
        "must been want after need required".split()
    )
    return {
        word.rstrip("s")
        for word in re.findall(r"[^\W\d_]{4,}", text.casefold())
        if word not in stop
    }


def _outside_snapshot(query: str, evidence: str) -> bool:
    """A static institutional policy cannot establish a person's record or a live fact."""
    q = " ".join(query.casefold().split())
    if any(
        re.search(pattern, q)
        for pattern in (
            r"\b(what|when|how|who|where)\b.*\bwill\b.*\b(in|by|next|after|be)\b",
            r"\b(last|next|this)\s+(year|month|week)\b",
            r"\b(telephone|phone|fax|contact details|opening hours|office hours)\b",
            r"\b(current|today.s|latest)\b.*\b(name|address|head|dean|president|director)\b",
            r"\b(did i|did we|have i|have we|was i|am i currently)\b",
            r"\b(my|our)\s+(own |current |last )?(balance|record|result|score|status)\b",
            r"\b(specific|particular|individual)\s+(case|person|employee|professor|student)\b",
            r"\b(compare|comparison|versus|vs)\b.*\b(colleges?|universit\w+|schools?)\b",
            r"\b(other|different)\b.*\b(universities|colleges|schools)\b.*\bcompare\b",
        )
    ):
        return True
    # Require an explicit basis for dated and named constraints. A cycle mentioned
    # in a different context is still subject to human review.
    dates = re.findall(r"\b(?:19|20)\d\d\b", q)
    substantive = " ".join(
        line
        for line in evidence.splitlines()
        if not re.search(r"review|revis(ed|ion)|approv(ed|al)", line, re.I)
    )
    if any(year not in substantive for year in dates):
        return True
    if re.search(r"\b(university|college|institute) of \w+", q):
        return True
    names = re.findall(r"\b([A-Z][\w-]+)(?:['’]s|\s+University\b|\s+College\b)", query)
    return any(
        n.casefold() not in {"york", "what", "who", "how", "where", "when", "which", "the"}
        and n.casefold() not in evidence.casefold()
        for n in names
    )


def finalize(query: str, chunks: Sequence[ScoredChunk], raw: str, value: float) -> Outcome:
    """Only source text can become policy guidance for a versioned index."""
    if reconcile_refusal(False, raw)[0]:
        return reject("model", value)
    try:
        pick = Selection.model_validate_json(raw.strip())
    except ValidationError:
        # Legacy, unversioned callers can supply free text. Never treat generated
        # location fields as evidence, even for those callers.
        if any(c.metadata.get("snapshot") for c in chunks) or raw.lstrip().startswith(("{", "[")):
            return reject("invalid_output", value)
        text = re.sub(r"\[Source:[^\]]*\]", "", raw).strip()
        if not text or re.search(r"\[P\d+\]", text):
            return reject("invalid_output", value)
        return Outcome(
            status="answer",
            reason="legacy",
            answer=text,
            sources=build_sources(chunks),
            confidence=value,
        )
    if pick.decision == "refuse":
        return reject("model", value)
    if pick.decision == "clarify" and not pick.passages:
        return clarify("Which policy, program, assessment type and stage apply to your situation?")
    handles = {f"P{i}": c for i, c in enumerate(chunks, 1)}
    if pick.decision != "answer" or not pick.passages or not set(pick.passages) <= handles.keys():
        return reject("invalid_selection", value)
    selected = [handles[h] for h in dict.fromkeys(pick.passages)]
    if len({c.metadata.get("snapshot") for c in selected}) != 1:
        return reject("mixed_snapshot", value)
    if any(not c.chunk_id or not c.text.strip() for c in selected):
        return reject("missing_evidence", value)
    # An overlap guard catches obvious mismatches. It cannot establish entailment.
    evidence = " ".join(c.text for c in selected)
    if _outside_snapshot(query, evidence):
        return reject("outside_snapshot", value)
    terms = _terms(query)
    if terms and not terms.intersection(_terms(evidence)):
        return reject("off_topic", value)
    if any(c.metadata.get("_incomplete") for c in selected):
        return reject("incomplete", value)
    selected = passages(selected)
    sources = build_sources(selected, min_score=-1)
    text = "\n\n".join(f"[{i}] {c.text}" for i, c in enumerate(selected, 1))
    return Outcome(
        status="answer", reason="extract", answer=text, sources=sources, confidence=value
    )


def generate_answer(
    query: str,
    chunks: Sequence[ScoredChunk],
    confidence_threshold: float | None = None,
    confidence: float | None = None,
) -> dict[str, Any]:
    query = sanitize_query(query)
    if prompt := preflight(query):
        return prompt.payload()
    refused, value = gate_decision(chunks, confidence, confidence_threshold)
    if refused:
        return reject("gate", value).payload()
    response = _client.chat.completions.create(
        model=settings.llm_model,
        messages=_llm_messages(query, chunks),
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_tokens,
        response_format={"type": "json_object"},
    )
    choice = response.choices[0]
    if choice.finish_reason == "length":
        return reject("truncated", value).payload()
    outcome = finalize(query, chunks, choice.message.content or "", value)
    logger.info("Answer evaluated", extra={"status": outcome.status, "count": len(outcome.sources)})
    return outcome.payload()


active_stream: ContextVar[dict[str, Any] | None] = ContextVar("active_stream", default=None)


def stream_tokens(query: str, chunks: Sequence[ScoredChunk]) -> Iterator[str]:
    """Private model deltas. Callers must finalize the entire selection before display."""
    stream = _client.chat.completions.create(
        model=settings.llm_model,
        messages=_llm_messages(sanitize_query(query), chunks),
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_tokens,
        response_format={"type": "json_object"},
        stream=True,
    )
    state = active_stream.get()
    if state is not None:
        state["close"] = getattr(stream, "close", None)
    try:
        if state and state.get("cancelled"):
            return
        for event in stream:
            if event.choices:
                if event.choices[0].finish_reason == "length":
                    raise ValueError("Incomplete selection")
                delta = event.choices[0].delta.content
                if delta:
                    yield delta
    finally:
        if state is not None:
            state.pop("close", None)
        close = getattr(stream, "close", None)
        if close:
            close()
