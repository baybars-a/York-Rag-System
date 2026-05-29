from typing import Dict, Any

from src.vectorstore.chroma_store import ChromaVectorStore
from src.bm25.bm25_index import BM25Index
from src.retrieval.rrf_fusion import rrf_fusion
from src.reranker.cross_encoder import CrossEncoderReranker
from src.llm.query_rewriter import rewrite_query
from src.config.settings import settings
from src.utils.logger import get_logger

logger = get_logger(__name__)


class RetrievalPipeline:
    """
    Full hybrid retrieval pipeline:
      QueryRewrite → BM25 → VectorSearch → RRF → CrossEncoder → Top-K chunks
    """

    def __init__(self):
        self.vector_store = ChromaVectorStore()
        self.bm25_index = BM25Index()
        self.reranker = CrossEncoderReranker()

        loaded = self.bm25_index.load()
        if not loaded:
            logger.warning("BM25 index not found — run `scripts/ingest.py` first.")

    # ------------------------------------------------------------------
    def retrieve(
        self,
        query: str,
        use_rewriting: bool = False,
        top_k_retrieve: int | None = None,
        top_k_rerank: int | None = None,
    ) -> Dict[str, Any]:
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
        logger.info(f"RRF fusion: {len(fused)} candidates", extra={"rrf_k": settings.rrf_k})

        # 5. Cross-encoder reranking
        final_chunks = self.reranker.rerank(rewritten, fused, top_k=k_rerank)
        logger.info(
            f"Final top-{len(final_chunks)} chunks",
            extra={"scores": [round(c[2], 4) for c in final_chunks]},
        )

        return {
            "original_query": query,
            "rewritten_query": rewritten,
            "bm25_results": bm25_results,
            "vector_results": vector_results,
            "fused_results": fused,
            "final_chunks": final_chunks,
        }
