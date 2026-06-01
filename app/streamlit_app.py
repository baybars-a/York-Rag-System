"""
University Policy RAG — Streamlit Interface
"""
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(
    page_title="UniQ — University Policy Assistant",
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


if "history" not in st.session_state:
    st.session_state.history = []
if "debug_mode" not in st.session_state:
    st.session_state.debug_mode = False
if "use_rewriting" not in st.session_state:
    st.session_state.use_rewriting = False


# ── Sidebar ────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("🎓 UniQ RAG")
    st.caption("University Policy Assistant")
    st.divider()

    st.session_state.debug_mode = st.toggle(
        "🔍 Debug mode", value=st.session_state.debug_mode
    )
    st.session_state.use_rewriting = st.toggle(
        "✏️ Query rewriting (slower)",
        value=st.session_state.use_rewriting,
        help="Rewrites your query with the LLM before retrieval. Improves recall but adds latency.",
    )

    st.divider()
    st.subheader("Query History")
    if st.session_state.history:
        for i, item in enumerate(reversed(st.session_state.history)):
            st.button(
                item["query"][:55] + ("…" if len(item["query"]) > 55 else ""),
                key=f"hist_{i}",
                use_container_width=True,
            )
    else:
        st.caption("No queries yet.")

    st.divider()
    if st.button("🗑 Clear history", use_container_width=True):
        st.session_state.history = []
        st.rerun()


# ── Helpers ────────────────────────────────────────────────────────────────
def _render_sources(sources: list) -> None:
    with st.expander(f"📄 Sources ({len(sources)})"):
        for src in sources:
            # Score is a sigmoid-calibrated relevance probability in [0, 1]
            st.markdown(
                f"**{src['file_name']}** · page {src['page_number']} · "
                f"`{src['chunk_id']}` · relevance **{src['score']:.2%}**"
            )
            st.caption(src["text_preview"])
            st.divider()


def _render_debug(retrieval: dict) -> None:
    with st.expander("🔬 Debug: Retrieval pipeline"):
        orig = retrieval.get("original_query", "")
        rewr = retrieval.get("rewritten_query", "")
        if orig != rewr:
            st.markdown(f"**Rewritten query:** `{rewr}`")
        else:
            st.caption("Query rewriting was off — query used as-is.")

        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**BM25 top-5** (normalised score)")
            for doc, meta, score in (retrieval.get("bm25_results") or [])[:5]:
                st.caption(
                    f"{meta.get('file_name','?')} p{meta.get('page_number','?')} "
                    f"score={score:.4f}\n{doc[:120]}…"
                )
        with col2:
            st.markdown("**Vector top-5** (cosine similarity)")
            for doc, meta, score in (retrieval.get("vector_results") or [])[:5]:
                st.caption(
                    f"{meta.get('file_name','?')} p{meta.get('page_number','?')} "
                    f"sim={score:.4f}\n{doc[:120]}…"
                )

        st.markdown("**After RRF → cross-encoder (final order, relevance probability)**")
        for i, (doc, meta, score) in enumerate(retrieval.get("final_chunks") or []):
            st.caption(
                f"{i+1}. {meta.get('file_name','?')} p{meta.get('page_number','?')} "
                f"{meta.get('chunk_id','?')} relevance={score:.2%}\n{doc[:150]}…"
            )


# ── Chat history display ───────────────────────────────────────────────────
st.title("🎓 University Policy Assistant")
st.caption("Answers are grounded in indexed policy documents — sources shown for every response.")

for item in st.session_state.history:
    with st.chat_message("user"):
        st.write(item["query"])
    with st.chat_message("assistant"):
        r = item["result"]
        if r.get("refused"):
            st.warning(r["answer"], icon="⚠️")
        else:
            st.write(r["answer"])
        if r.get("sources"):
            _render_sources(r["sources"])
        if st.session_state.debug_mode and item.get("debug"):
            _render_debug(item["debug"])


# ── Input ──────────────────────────────────────────────────────────────────
query = st.chat_input("Ask about university policies…")

if query:
    with st.chat_message("user"):
        st.write(query)

    retrieval_result = {}
    gen_result: dict = {}

    with st.chat_message("assistant"):
        with st.spinner("Retrieving and generating answer…"):
            try:
                pipeline = get_pipeline()
                generate_answer = get_generator()

                retrieval_result = pipeline.retrieve(
                    query, use_rewriting=st.session_state.use_rewriting
                )
                chunks = retrieval_result["final_chunks"]
                gen_result = generate_answer(query, chunks)

                if gen_result.get("refused"):
                    st.warning(gen_result["answer"], icon="⚠️")
                else:
                    st.write(gen_result["answer"])

                if gen_result.get("sources"):
                    _render_sources(gen_result["sources"])

                if st.session_state.debug_mode:
                    _render_debug(retrieval_result)

            except Exception as exc:
                st.error(f"Error: {exc}")
                gen_result = {
                    "answer": str(exc),
                    "refused": False,
                    "sources": [],
                    "confidence": 0.0,
                }

    st.session_state.history.append(
        {"query": query, "result": gen_result, "debug": retrieval_result}
    )
    st.rerun()
