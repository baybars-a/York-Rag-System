#!/bin/sh
# docker-entrypoint.sh — waits for Ollama, pulls the model, then starts the
# service named by $SERVICE ("api" for FastAPI, "streamlit" for the legacy UI).
set -e

OLLAMA_HOST="${OLLAMA_HOST:-http://localhost:11434}"
MODEL="${LLM_MODEL:-llama3.2:3b}"
SERVICE="${SERVICE:-api}"

echo "[startup] Waiting for Ollama at ${OLLAMA_HOST} ..."
until curl -sf "${OLLAMA_HOST}/api/tags" > /dev/null 2>&1; do
    printf "."
    sleep 3
done
echo ""
echo "[startup] Ollama is ready."

echo "[startup] Ensuring model '${MODEL}' is available (pulls once, cached in volume)..."
curl -s "${OLLAMA_HOST}/api/pull" \
    -H "Content-Type: application/json" \
    -d "{\"model\": \"${MODEL}\"}" \
    --no-buffer | grep -E '"status"|"error"' | tail -5
echo ""
echo "[startup] Model ready."

case "${SERVICE}" in
  api)
    # 0.0.0.0 is correct *inside* the container: the compose network is the
    # boundary, and the port is never published to the host (see
    # docker-compose.yml). The service still refuses to boot without
    # API_SHARED_SECRET unless ALLOW_UNAUTHENTICATED=1.
    echo "[startup] Starting FastAPI RAG service on :8000 ..."
    exec python -m uvicorn api.main:app --host 0.0.0.0 --port 8000
    ;;
  streamlit)
    echo "[startup] Starting Streamlit on :8501 ..."
    exec streamlit run app/streamlit_app.py \
        --server.address=0.0.0.0 \
        --server.port=8501 \
        --server.headless=true
    ;;
  *)
    echo "[startup] Unknown SERVICE='${SERVICE}' (expected 'api' or 'streamlit')" >&2
    exit 1
    ;;
esac
