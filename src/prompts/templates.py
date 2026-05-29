from typing import List, Tuple, Dict, Any

SYSTEM_PROMPT = """\
You are a university policy assistant. Your answers must be grounded EXCLUSIVELY in the
retrieved policy document excerpts provided in each request.

ABSOLUTE RULES:
1. Only use information present in the provided CONTEXT chunks.
2. Cite every factual claim using the format [Source: <filename>, page <N>, <chunk_id>].
3. If multiple chunks support a point, cite all of them.
4. If the context does not contain sufficient information to answer, output the exact
   REFUSAL message below — nothing else.
5. Never speculate, infer, or hallucinate information beyond the context.

REFUSAL MESSAGE:
"I could not find sufficient evidence in the university policy corpus to answer confidently."
"""

_ANSWER_TEMPLATE = """\
Answer the following question using ONLY the context below.

CONTEXT:
{context}

QUESTION: {question}

INSTRUCTIONS:
- Be concise and professional.
- Cite every claim: [Source: filename, page N, chunk_id].
- If evidence is insufficient, output the exact refusal message.

ANSWER:"""


def build_answer_prompt(question: str, chunks: List[Tuple[str, Dict[str, Any], float]]) -> str:
    context_blocks = []
    for i, (doc, meta, score) in enumerate(chunks):
        fname = meta.get("file_name", "unknown")
        page = meta.get("page_number", "N/A")
        cid = meta.get("chunk_id", f"chunk_{i}")
        context_blocks.append(
            f"[{i + 1}] {fname} | page {page} | {cid} | score {score:.4f}\n{doc}"
        )
    context = "\n\n---\n\n".join(context_blocks)
    return _ANSWER_TEMPLATE.format(context=context, question=question)
