from __future__ import annotations

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # ── Local LLM via Ollama ─────────────────────────────────────────────
    llm_model: str = "llama3.2:3b"
    ollama_host: str = "http://localhost:11434"
    llm_temperature: float = 0.1
    llm_max_tokens: int = 600

    # ── Local embeddings via SentenceTransformers ────────────────────────
    # Model is downloaded once (~90 MB) and cached in the Docker image.
    embedding_model: str = "all-MiniLM-L6-v2"
    # all-MiniLM-L6-v2 truncates inputs at 256 WordPiece tokens. Anything longer
    # is silently discarded before embedding, so chunk_size is bounded by this.
    embedding_max_seq_length: int = 256

    # ── Storage ──────────────────────────────────────────────────────────
    chroma_path: str = "./data/chroma_db"
    # Directory: bm25s persists an inverted index across several files.
    bm25_index_path: str = "./data/bm25_index"
    docs_path: str = "./data/documents"
    collection_name: str = "university_policies"

    # ── Chunking ─────────────────────────────────────────────────────────
    # Denominated in the *embedding model's* WordPiece tokens (see chunker.py).
    chunk_size: int = 200
    chunk_overlap: int = 40

    # ── Retrieval ────────────────────────────────────────────────────────
    top_k_retrieve: int = 20
    top_k_rerank: int = 6
    rrf_k: int = 60
    # Applies to cross-encoder scores, which live in [0, 1]. RRF scores are on a
    # different scale entirely — see `rrf_gate_threshold`.
    confidence_threshold: float = 0.3
    # Minimum score for a chunk to be *shown* as a citation. Everything retrieved
    # still goes into the LLM's context; this only governs what the UI claims the
    # answer is grounded in. Listing a chunk the reranker scored at 0.000 as a
    # "source" actively misleads — it inflates the source count and invites a
    # reader to check a document that contributed nothing.
    min_display_source_score: float = 0.01

    # ── Adaptive confidence-gated retrieval (opt-in; see src/retrieval/confidence.py)
    # Retained behind flags as a negative result: RRF-only beat both adaptive and
    # full rerank on the hand-written eval set. Default OFF.
    adaptive_rerank: bool = False        # trust CE order only when it is confident
    rerank_trust_threshold: float = 0.5  # CE top-1 relevance above which to trust it
    rerank_skip_on_agreement: bool = False  # skip CE when BM25+vector agree on top doc

    # ── API layer ────────────────────────────────────────────────────────
    # Shared secret the Next.js server must present to call the RAG service.
    # Empty is fail-closed: the service refuses to boot unless ALLOW_UNAUTHENTICATED=1.
    api_shared_secret: str = ""
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    max_query_chars: int = 1000

    # ── Misc ─────────────────────────────────────────────────────────────
    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── Derived ──────────────────────────────────────────────────────────
    @property
    def max_rrf_score(self) -> float:
        """Highest attainable RRF score: both retrievers rank the same doc #1."""
        return 2.0 / (self.rrf_k + 1)

    @property
    def skip_rrf_threshold(self) -> float:
        """Single source of truth for the reranker-skip cutoff."""
        return self.max_rrf_score

    @property
    def rrf_gate_threshold(self) -> float:
        """Refusal cutoff for RRF-scored results — half of the maximum.

        `confidence_threshold` (0.3) is meaningless against RRF scores, whose
        ceiling is 2/(k+1) ≈ 0.033; comparing them refuses every query.
        """
        return 0.5 * self.max_rrf_score

    @model_validator(mode="after")
    def _validate(self) -> Settings:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError(
                f"chunk_overlap ({self.chunk_overlap}) must be < chunk_size ({self.chunk_size})"
            )
        # Leave room for the [CLS] and [SEP] tokens the embedder adds.
        limit = self.embedding_max_seq_length - 2
        if self.chunk_size > limit:
            raise ValueError(
                f"chunk_size ({self.chunk_size}) exceeds the embedding model's usable "
                f"context ({limit} tokens); chunks would be silently truncated"
            )
        return self


settings = Settings()
