"""
University Policy RAG — Streamlit Interface
"""
import sys
import os

# Allow running from project root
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

# ── Custom CSS ─────────────────────────────────────────────────────────────
with open(os.path.join(os.path.dirname(__file__), "styles", "custom.css")) as f:
    st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

# ── Lazy-load pipeline (cached) ────────────────────────────────────────────
@st.cache_resource(show_spinner="Loading RAG pipeline…")
def get_pipeline():
    from src.retrieval.pipeline import RetrievalPipeline
    return RetrievalPipeline()


@st.cache_resource(show_spinner=False)
def get_generator():
    from src.llm.generator import generate_answer
    return generate_answer


# ── Session state ──────────────────────────────────────────────────────────
if "history" not in st.session_state:
    st.session_state.history = []   # list of {"query": ..., "result": ...}
if "debug_mode" not in st.session_state:
    st.session_state.debug_mode = False

# ── Sidebar ────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("🎓 UniQ RAG")
    st.caption("University Policy Assistant")
    st.divider()

    st.session_state.debug_mode = st.toggle("🔍 Debug mode", value=st.session_state.debug_mode)

    st.divider()
    st.subheader("Query History")
    if st.session_state.history:
        for i, item in enumerate(reversed(st.session_state.history)):
            if st.button(
                item["query"][:55] + ("…" if len(item["query"]) > 55 else ""),
                key=f"hist_{i}",
                use_container_width=True,
            ):
                st.session_state.selected_history = len(st.session_state.history) - 1 - i
    else:
        st.caption("No queries yet.")

    st.divider()
    if st.button("🗑 Clear history", use_container_width=True):
        st.session_state.history = []
        st.rerun()

# ── Main area ──────────────────────────────────────────────────────────────
st.title("🎓 University Policy Assistant")
st.caption("Ask questions about university policies. Answers are grounded in indexed documents.")

# Chat display
chat_container = st.container()

with chat_container:
    for item in st.session_state.history:
        with st.chat_message("user"):
            st.write(item["query"])
        with st.chat_message("assistant"):
            _r = item["result"]
            if _r.get("refused"):
                st.warning(_r["answer"], icon="⚠️")
            else:
                st.write(_r["answer"])

            # Sources expander
            if _r.get("sources"):
                with st.expander(f"📄 Sources ({len(_r['sources'])})"):
                    for src in _r["sources"]:
                        st.markdown(
                            f"**{src['file_name']}** · page {src['page_number']} · "
                            f"`{src['chunk_id']}` · score **{src['score']:.4f}**"
                        )
                        st.caption(src["text_preview"])
                        st.divider()

            # Debug panel
            if st.session_state.debug_mode and "debug" in item:
                dbg = item["debug"]
                with st.expander("🔬 Debug: Retrieval details"):
                    st.markdown(f"**Rewritten query:** `{dbg.get('rewritten_query', '')}`")
                    col1, col2 = st.columns(2)
                    with col1:
                        st.markdown("**BM25 top results**")
                        for doc, meta, score in (dbg.get("bm25_results") or [])[:5]:
                            st.caption(
                                f"{meta.get('file_name','?')} p{meta.get('page_number','?')} "
                                f"score={score:.4f}\n{doc[:120]}…"
                            )
                    with col2:
                        st.markdown("**Vector top results**")
                        for doc, meta, score in (dbg.get("vector_results") or [])[:5]:
                            st.caption(
                                f"{meta.get('file_name','?')} p{meta.get('page_number','?')} "
                                f"score={score:.4f}\n{doc[:120]}…"
                            )

                    st.markdown("**After RRF → Cross-encoder (final order)**")
                    for i, (doc, meta, score) in enumerate(dbg.get("final_chunks") or []):
                        st.caption(
                            f"{i+1}. {meta.get('file_name','?')} p{meta.get('page_number','?')} "
                            f"{meta.get('chunk_id','?')} score={score:.4f}\n{doc[:150]}…"
                        )

# ── Input ──────────────────────────────────────────────────────────────────
query = st.chat_input("Ask about university policies…")

if query:
    with st.chat_message("user"):
        st.write(query)

    with st.chat_message("assistant"):
        with st.spinner("Retrieving and generating answer…"):
            try:
                pipeline = get_pipeline()
                generate_answer = get_generator()

                retrieval_result = pipeline.retrieve(query)
                chunks = retrieval_result["final_chunks"]
                gen_result = generate_answer(query, chunks)
                gen_result["debug"] = retrieval_result

                if gen_result.get("refused"):
                    st.warning(gen_result["answer"], icon="⚠️")
                else:
                    st.write(gen_result["answer"])

                if gen_result.get("sources"):
                    with st.expander(f"📄 Sources ({len(gen_result['sources'])})"):
                        for src in gen_result["sources"]:
                            st.markdown(
                                f"**{src['file_name']}** · page {src['page_number']} · "
                                f"`{src['chunk_id']}` · score **{src['score']:.4f}**"
                            )
                            st.caption(src["text_preview"])
                            st.divider()

                if st.session_state.debug_mode:
                    with st.expander("🔬 Debug: Retrieval details"):
                        st.markdown(f"**Rewritten query:** `{retrieval_result['rewritten_query']}`")
                        col1, col2 = st.columns(2)
                        with col1:
                            st.markdown("**BM25 top results**")
                            for doc, meta, score in retrieval_result["bm25_results"][:5]:
                                st.caption(
                                    f"{meta.get('file_name','?')} p{meta.get('page_number','?')} "
                                    f"score={score:.4f}\n{doc[:120]}…"
                                )
                        with col2:
                            st.markdown("**Vector top results**")
                            for doc, meta, score in retrieval_result["vector_results"][:5]:
                                st.caption(
                                    f"{meta.get('file_name','?')} p{meta.get('page_number','?')} "
                                    f"score={score:.4f}\n{doc[:120]}…"
                                )
                        st.markdown("**After RRF → Cross-encoder (final order)**")
                        for i, (doc, meta, score) in enumerate(retrieval_result["final_chunks"]):
                            st.caption(
                                f"{i+1}. {meta.get('file_name','?')} p{meta.get('page_number','?')} "
                                f"{meta.get('chunk_id','?')} score={score:.4f}\n{doc[:150]}…"
                            )

            except Exception as exc:
                st.error(f"Error: {exc}")
                gen_result = {"answer": str(exc), "refused": False, "sources": [], "confidence": 0.0}

    st.session_state.history.append({"query": query, "result": gen_result, "debug": retrieval_result if "retrieval_result" in locals() else {}})
    st.rerun()
