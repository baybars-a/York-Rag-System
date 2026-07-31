"""
University Policy RAG — Streamlit Interface
"""

import html
import os

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(
    page_title="York University · Policy Assistant",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

with open(os.path.join(os.path.dirname(__file__), "styles", "custom.css")) as f:
    st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)


@st.cache_resource(show_spinner="Loading RAG pipeline…")
def get_pipeline():
    from src.retrieval.pipeline import RetrievalPipeline

    return RetrievalPipeline()


@st.cache_resource(show_spinner=False)
def get_generator():
    from src.llm.generator import generate_answer

    return generate_answer


for _key, _default in (
    ("history", []),
    ("debug_mode", False),
    ("use_rewriting", False),
    ("pending_query", None),
):
    if _key not in st.session_state:
        st.session_state[_key] = _default

# Cap on retained conversation turns (see the eviction at the bottom of the file).
MAX_HISTORY = 50

STARTER_PROMPTS = [
    "How do I get academic accommodation for a disability?",
    "What's the process to appeal or reappraise a grade?",
    "Do I need ethics approval to run a study with human participants?",
    "What are the rules on alcohol at campus events?",
]

# ── Sidebar ────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("🎓 UniQ RAG")
    st.caption("York University · Policy corpus")
    st.divider()

    st.subheader("Recent questions")
    if st.session_state.history:
        for i, item in enumerate(reversed(st.session_state.history)):
            if st.button(
                item["query"][:55] + ("…" if len(item["query"]) > 55 else ""),
                key=f"hist_{i}",
                use_container_width=True,
            ):
                st.session_state.pending_query = item["query"]
                st.rerun()
    else:
        st.caption("No questions yet.")

    st.divider()
    # Progressive disclosure — power-user controls out of the default view.
    with st.expander("⚙ Advanced"):
        st.session_state.use_rewriting = st.toggle(
            "Rewrite my question first",
            value=st.session_state.use_rewriting,
            help=(
                "Rephrases your question with the LLM before searching. "
                "Can improve recall; adds latency."
            ),
        )
        st.session_state.debug_mode = st.toggle(
            "Show retrieval details",
            value=st.session_state.debug_mode,
            help="Reveals the per-stage retrieval scores and why each source was surfaced.",
        )
        if st.button("Clear conversation", use_container_width=True):
            st.session_state.history = []
            st.rerun()


# ── Helpers ────────────────────────────────────────────────────────────────
def _render_sources(sources: list) -> None:
    with st.expander(f"📄 Sources ({len(sources)})"):
        for src in sources:
            # Score is a sigmoid-rescaled cross-encoder relevance in [0, 1] — a
            # ranking score, not a calibrated probability.
            # Rendered as an official "policy record" card; all fields escaped.
            score = float(src.get("score", 0.0))
            chip_cls = "policy-source__chip" + ("" if score >= 0.5 else " is-low")
            fname = html.escape(str(src.get("file_name", "unknown")))
            page = html.escape(str(src.get("page_number", "N/A")))
            cid = html.escape(str(src.get("chunk_id", "unknown")))
            preview = html.escape(str(src.get("text_preview", "")))
            st.markdown(
                f"""
                <div class="policy-source">
                  <div class="policy-source__eyebrow">
                    <span>Policy source</span>
                    <span class="{chip_cls}">relevance {score:.0%}</span>
                  </div>
                  <div class="policy-source__title">{fname}</div>
                  <div class="policy-source__meta">page {page} · {cid}</div>
                  <p class="policy-source__preview">{preview}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )


def _stage_rows(chunks, limit: int = 5) -> list:
    """Compact, JSON-serialisable view of one retrieval stage."""
    return [
        {
            "file_name": c.metadata.get("file_name", "?"),
            "page_number": c.metadata.get("page_number") or "—",
            "score": round(float(c.score), 4),
            "preview": c.text[:120],
        }
        for c in (chunks or [])[:limit]
    ]


def _debug_summary(retrieval: dict) -> dict:
    """Everything the debug panel needs, and nothing else.

    The full retrieval result holds every candidate chunk's text; keeping one per
    turn in session state grows without bound for the life of the session.
    """
    from src.retrieval import confidence as _conf

    return {
        "original_query": retrieval.get("original_query", ""),
        "rewritten_query": retrieval.get("rewritten_query", ""),
        "bm25_top": _stage_rows(retrieval.get("bm25_results")),
        "vector_top": _stage_rows(retrieval.get("vector_results")),
        "explain": _conf.explain_retrieval(retrieval),
        "confidence": retrieval.get("confidence") or {},
    }


def _render_debug(summary: dict) -> None:
    with st.expander("🔬 Debug: Retrieval pipeline"):
        orig = summary.get("original_query", "")
        rewr = summary.get("rewritten_query", "")
        if orig != rewr:
            st.markdown(f"**Rewritten query:** `{rewr}`")
        else:
            st.caption("Query rewriting was off — query used as-is.")

        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**BM25 top-5** (score normalised by the query's max)")
            for row in summary.get("bm25_top", []):
                st.caption(
                    f"{row['file_name']} p{row['page_number']} "
                    f"score={row['score']:.4f}\n{row['preview']}…"
                )
        with col2:
            st.markdown("**Vector top-5** (cosine similarity)")
            for row in summary.get("vector_top", []):
                st.caption(
                    f"{row['file_name']} p{row['page_number']} "
                    f"cos={row['score']:.4f}\n{row['preview']}…"
                )

        st.markdown("**Why these results?** — provenance of each returned chunk across every stage")

        explain = summary.get("explain") or []
        if explain:
            st.dataframe(
                [
                    {
                        "#": r["rank"],
                        "file": r["file_name"],
                        "BM25 rank": r["bm25_rank"],
                        "vector rank": r["vector_rank"],
                        "vector sim": r["vector_similarity"],
                        "RRF rank": r["rrf_rank"],
                        "cross-enc.": r["cross_encoder_score"],
                        "why surfaced": r["why"],
                    }
                    for r in explain
                ],
                hide_index=True,
                use_container_width=True,
            )
        sig = summary.get("confidence") or {}
        if sig:
            st.caption(
                f"Gate signals — cross-encoder top-1: {sig.get('ce_top1', 0):.2%} · "
                f"vector top-1: {sig.get('vec_top1', 0):.2%} · "
                f"retriever agreement: {'yes' if sig.get('agreement') else 'no'}"
            )


def _grounding_badge(result: dict) -> str:
    """A small pill that surfaces whether the answer is grounded or a refusal.

    Checks the answer text too: the gate can open while the model still decides
    the evidence is insufficient, and badging that as "Grounded" would be wrong.
    """
    from src.llm.generator import REFUSAL_MESSAGE

    answer = str(result.get("answer", ""))
    if result.get("refused") or REFUSAL_MESSAGE.lower() in answer.lower():
        return '<span class="york-badge york-badge--none">Not covered in the policy corpus</span>'
    n = len(result.get("sources") or [])
    return (
        f'<span class="york-badge york-badge--ok">Grounded · '
        f"{n} source{'' if n == 1 else 's'}</span>"
    )


def _render_answer(result: dict) -> None:
    st.markdown(_grounding_badge(result), unsafe_allow_html=True)
    st.write(result.get("answer", ""))
    if result.get("sources"):
        _render_sources(result["sources"])


# ── Masthead ────────────────────────────────────────────────────────────────
st.markdown(
    """
    <div class="york-masthead">
      <span class="eyebrow">York University · Toronto</span>
      <h1>Policy Assistant</h1>
      <p class="lede">Ask about York's academic, employment, and campus policies.
      Every answer is grounded in the official policy corpus with its sources shown —
      and an honest &ldquo;no evidence&rdquo; when the corpus can't support a confident answer.</p>
      <div class="rule"></div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ── Empty state: teach scope with clickable starters (Claude pattern) ────────
if not st.session_state.history:
    st.markdown(
        '<div class="empty-hero"><h2>How can I help with York\'s policies?</h2>'
        "<p>Pick a starting point, or ask your own question below.</p></div>",
        unsafe_allow_html=True,
    )
    cols = st.columns(2)
    for i, prompt in enumerate(STARTER_PROMPTS):
        with cols[i % 2]:
            if st.button(prompt, key=f"starter_{i}", use_container_width=True):
                st.session_state.pending_query = prompt
                st.rerun()

# ── Conversation history ─────────────────────────────────────────────────────
for i, item in enumerate(st.session_state.history):
    with st.chat_message("user"):
        st.write(item["query"])
    with st.chat_message("assistant"):
        _render_answer(item["result"])
        if st.session_state.debug_mode and item.get("debug"):
            _render_debug(item["debug"])
        st.feedback("thumbs", key=f"fb_{i}")

# ── Input ──────────────────────────────────────────────────────────────────
query = st.chat_input("Ask about York's policies…") or st.session_state.pop("pending_query", None)

if query:
    with st.chat_message("user"):
        st.write(query)

    debug_summary: dict = {}
    gen_result: dict = {}

    with st.chat_message("assistant"):
        try:
            pipeline = get_pipeline()
            generate_answer = get_generator()

            with st.status("Searching York's policy corpus…", expanded=False) as status:
                retrieval_result = pipeline.retrieve(
                    query, use_rewriting=st.session_state.use_rewriting
                )
                status.update(label="Writing the answer…")
                gen_result = generate_answer(query, retrieval_result["final_chunks"])
                status.update(label="Done", state="complete")

            debug_summary = _debug_summary(retrieval_result)
            _render_answer(gen_result)
            if st.session_state.debug_mode:
                _render_debug(debug_summary)

        except Exception as exc:
            st.error(f"Something went wrong while answering: {exc}")
            gen_result = {"answer": str(exc), "refused": False, "sources": [], "confidence": 0.0}

    st.session_state.history.append({"query": query, "result": gen_result, "debug": debug_summary})
    # Bound the transcript: session state lives for the whole session and is held
    # server-side per connected user.
    if len(st.session_state.history) > MAX_HISTORY:
        st.session_state.history = st.session_state.history[-MAX_HISTORY:]
    st.rerun()
