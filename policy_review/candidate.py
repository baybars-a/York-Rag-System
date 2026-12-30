"""Single development-only intervention. Takes no IDs, answers, labels or reviewer data."""

import re


def missing_assessment(query, outcome, contexts):
    if outcome["status"] != "refused" or outcome["reason"] != "gate" or outcome["sources"]:
        return None
    q = " ".join(query.casefold().split())
    if not all(
        re.search(pattern, q)
        for pattern in (
            r"\b(exams?|examinations?|assessments?|tests?)\b",
            r"\b(faith|religio\w*|holy day|observance)\b",
            r"\b(absen\w*|conflict\w*|fall\w*|coincid\w*|move|miss\w*|reschedul\w*|overlap\w*)\b",
        )
    ):
        return None
    if re.search(
        r"\b(final\w*|mid[ -]?term\w*|in[ -]class|quiz\w*|term work|university of|"
        r"college of|other universit\w*|will|predict\w*|20\d\d)\b",
        q,
    ):
        return None
    # Require a single retrieved surrounding passage that distinguishes the two branches.
    for context in contexts:
        text = " ".join(context.casefold().split())
        if all(
            re.search(pattern, text)
            for pattern in (
                r"\breligious\b",
                r"\bfinal exam\w*",
                r"\b(term work|mid[ -]?term\w*|in[ -]class)\b",
            )
        ):
            return {
                "status": "clarify",
                "answer": "Is the conflict with a formal final exam or another assessment, "
                "such as an in-class test?",
                "sources": [],
                "reason": "missing_assessment_type",
            }
    return None
