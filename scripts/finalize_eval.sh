#!/usr/bin/env bash
# Everything that must run after the eval set changes, in dependency order.
#
# Chunk ids are content hashes, so re-ingestion or a chunker change invalidates
# every label; and a larger eval set changes every interval. Running these piecemeal
# is how a repo ends up with a README quoting four different eval sets. This is the
# one entry point.
#
# Usage:  bash scripts/finalize_eval.sh [--k 5]
set -euo pipefail
cd "$(dirname "$0")/.."

K=5
if [ "${1:-}" = "--k" ]; then K="${2:?--k needs a value}"; fi

EVAL_DIR=data/eval
COMBINED="${EVAL_DIR}/qa_combined.json"

echo "=== 1/5 compile question sources into chunk-id labels ==="
bash scripts/build_combined_eval.sh

echo
echo "=== 2/5 characterise the sets (lexical-bias check) ==="
# Deliberately before the component decisions: if the generated questions turn out
# to be lexically biased toward their source, the BM25 verdict below cannot be
# trusted and this is where that shows up.
python -m scripts.eval_set_stats

echo
echo "=== 3/5 decide whether each component earns its place (k=${K}) ==="
python -m scripts.decide_components --eval "$COMBINED" --k "$K"

echo
echo "=== 4/5 ablation + failure modes on the combined set ==="
python -m scripts.ablation --eval "$COMBINED" --ks 1 3 5 10
python -m scripts.error_analysis --eval "$COMBINED" --k "$K"

echo
echo "=== 5/5 regenerate charts ==="
python -m scripts.plot_benchmarks

echo
echo "Done. Updated reports:"
ls -1 "${EVAL_DIR}"/*.md
echo
echo "REMINDER: the README quotes these numbers. Update it in the same commit."
