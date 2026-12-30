#!/bin/sh
set -eu
case "${SERVICE:-api}" in
  init)
    python -m scripts.require_model --pull
    exec python -m scripts.ingest ;;
  api)
    python -m scripts.require_model
    python -c 'from src.ingestion.snapshot import current, records; records(current())'
    exec python -m uvicorn api.main:app --host 0.0.0.0 --port 8000 ;;
  streamlit)
    python -m scripts.require_model
    exec streamlit run app/streamlit_app.py --server.address=0.0.0.0 --server.port=8501 ;;
  *) echo "Unsupported service" >&2; exit 1 ;;
esac
