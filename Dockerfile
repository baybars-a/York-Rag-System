# ── Stage 1: Builder ────────────────────────────────────────────────────────
FROM python:3.12-slim-bookworm AS builder

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --user --index-url https://download.pytorch.org/whl/cpu torch==2.6.0 && pip install --no-cache-dir --user -r requirements.txt

# Pre-download HuggingFace models into the image so containers start instantly.
# all-MiniLM-L6-v2  (~90 MB)  — embedding model (and the chunker's tokenizer)
# ms-marco-MiniLM-L-6-v2 (~91 MB) — cross-encoder reranker
RUN python -c "\
from sentence_transformers import SentenceTransformer, CrossEncoder; \
from transformers import AutoTokenizer; \
SentenceTransformer('all-MiniLM-L6-v2', revision='1110a243fdf4706b3f48f1d95db1a4f5529b4d41'); \
AutoTokenizer.from_pretrained('sentence-transformers/all-MiniLM-L6-v2', revision='1110a243fdf4706b3f48f1d95db1a4f5529b4d41'); \
CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2', revision='233902d25c440f23af6f7d6e94d2946bac0bee0a'); \
print('Models cached.')"

# ── Stage 2: Runtime ────────────────────────────────────────────────────────
FROM python:3.12-slim-bookworm AS runtime

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Run as an unprivileged user: a container process that only reads a corpus and
# serves HTTP has no reason to be able to write outside its own data directory.
RUN groupadd -r raguser && useradd -r -g raguser -m -d /home/raguser raguser

WORKDIR /app

# Python packages and the HuggingFace model cache, owned by the runtime user.
COPY --from=builder --chown=raguser:raguser /root/.local /home/raguser/.local
COPY --from=builder --chown=raguser:raguser /root/.cache/huggingface /home/raguser/.cache/huggingface

ENV PATH=/home/raguser/.local/bin:$PATH
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app
ENV HF_HOME=/home/raguser/.cache/huggingface

# Application code
COPY --chown=raguser:raguser src/       ./src/
COPY --chown=raguser:raguser api/       ./api/
COPY --chown=raguser:raguser app/       ./app/
COPY --chown=raguser:raguser scripts/   ./scripts/
COPY --chown=raguser:raguser docker-entrypoint.sh ./docker-entrypoint.sh
RUN chmod +x docker-entrypoint.sh

# Persistent data directories (overridden by volumes in compose)
RUN mkdir -p data/documents data/index \
    && chown -R raguser:raguser /app

USER raguser

# SERVICE=api (default) → FastAPI on 8000; SERVICE=streamlit → Streamlit on 8501.
ENV SERVICE=api
EXPOSE 8000 8501

ENTRYPOINT ["./docker-entrypoint.sh"]
