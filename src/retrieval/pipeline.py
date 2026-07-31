from __future__ import annotations

from typing import Any

from src.bm25.bm25_index import BM25Index
from src.config.settings import settings
from src.llm.query_rewriter import rewrite_query
from src.reranker.cross_encoder import CrossEncoderReranker
from src.retrieval import confidence as conf
from src.retrieval.rrf_fusion import rrf_fusion
from src.retrieval.utils import top_doc_agreement
from src.utils.logger import get_logger
from src.vectorstore.chroma_store import ChromaVectorStore

logger = get_logger(__name__)


class RetrievalPipeline:
    """
    Full hybrid retrieval pipeline:
      QueryRewrite → BM25 → VectorSearch → RRF → CrossEncoder → Top-K chunks

    Every stage returns `ScoredChunk`s carrying their own `ScoreType`, so a
    downstream consumer (notably the refusal gate) always knows which scale the
    score it is reading lives on.
    """

    def __init__(self) -> None:
        self.vector_store = ChromaVectorStore()
        self.bm25_index = BM25Index()
        self.reranker = CrossEncoderReranker()

        loaded = self.bm25_index.load()
        if not loaded:
            logger.warning("BM25 index not found — run `python -m scripts.ingest` first.")

    # ------------------------------------------------------------------
    def retrieve(
        self,
        query: str,
        use_rewriting: bool = False,
        top_k_retrieve: int | None = None,
        top_k_rerank: int | None = None,
    ) -> dict[str, Any]:
        k_ret = top_k_retrieve or settings.top_k_retrieve
        k_rerank = top_k_rerank or settings.top_k_rerank

        # 1. Query rewriting
        rewritten = rewrite_query(query) if use_rewriting else query

        # 2. BM25 retrieval
        bm25_results = self.bm25_index.query(rewritten, top_k=k_ret)
        logger.info(f"BM25: {len(bm25_results)} results")

        # 3. Vector retrieval
        vector_results = self.vector_store.query(rewritten, top_k=k_ret)
        logger.info(f"Vector: {len(vector_results)} results")

        # 4. RRF fusion
        fused = rrf_fusion(bm25_results, vector_results, k=settings.rrf_k)
        logger.info(
            f"RRF fusion: {len(fused)} candidates", extra={"rrf_k": settings.rrf_k}
        )

        # 5. Cross-encoder reranking — with optional adaptive / skip policies.
        # Signals used by the policies are model-free and come from stages 2-4.
        agreement = top_doc_agreement(bm25_results, vector_results)
        rrf_top1 = fused[0].score if fused else 0.0

        if settings.rerank_skip_on_agreement and conf.should_skip_reranker(
            agreement, rrf_top1, settings.skip_rrf_threshold
        ):
            # Strong retriever agreement — trust RRF, skip the cross-encoder.
            # The returned chunks keep ScoreType.RRF so the gate uses the RRF scale.
            final_chunks = list(fused[:k_rerank])
            reranked = final_chunks
            logger.info(
                "Cross-encoder skipped (retriever agreement)",
                extra={"rrf_top1": rrf_top1},
            )
        else:
            reranked = self.reranker.rerank(rewritten, fused, top_k=k_rerank)
            if settings.adaptive_rerank:
                # Keep the higher-recall RRF order unless the CE is confident.
                ce_top1 = reranked[0].score if reranked else 0.0
                if ce_top1 < settings.rerank_trust_threshold:
                    final_chunks = list(fused[:k_rerank])
                    logger.info(
                        "Adaptive: CE not confident, kept RRF order",
                        extra={"ce_top1": round(ce_top1, 4)},
                    )
                else:
                    final_chunks = list(reranked)
            else:
                final_chunks = list(reranked)

        logger.info(
            f"Final top-{len(final_chunks)} chunks",
            extra={
                "score_type": final_chunks[0].score_type.value if final_chunks else None,
                "scores": [round(c.score, 4) for c in final_chunks],
            },
        )

        result: dict[str, Any] = {
            "original_query": query,
            "rewritten_query": rewritten,
            "bm25_results": bm25_results,
            "vector_results": vector_results,
            "fused_results": fused,
            "reranked_results": reranked,
            "final_chunks": final_chunks,
        }
        result["confidence"] = conf.extract_signals(result)
        return result
