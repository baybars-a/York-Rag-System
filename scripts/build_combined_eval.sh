#!/usr/bin/env bash
# Merge the hand-written and LLM-generated question sources into one eval set,
# then compile it to chunk-id labels.
#
# The two sources stay separate on disk on purpose: the hand-written questions
# are human-authored and the generated ones are only span-verified, so any result
# that differs between them needs to be reported that way rather than averaged
# into a single number. This produces all three compiled sets.
set -euo pipefail
cd "$(dirname "$0")/.."

EVAL_DIR=data/eval
HAND="${EVAL_DIR}/handwritten_questions.jsonl"
GEN="${EVAL_DIR}/generated_questions.jsonl"
COMBINED="${EVAL_DIR}/combined_questions.jsonl"

[ -f "$HAND" ] || { echo "missing $HAND"; exit 1; }
[ -f "$GEN" ]  || { echo "missing $GEN — run scripts/generate_eval_set_v2.py first"; exit 1; }

# The hand-written file carries the out-of-scope probes; the generated file is
# in-scope only. Concatenating keeps both halves of the refusal evaluation.
cat "$HAND" "$GEN" > "$COMBINED"

echo "[eval] hand-written: $(grep -c . "$HAND") lines"
echo "[eval] generated:    $(grep -c . "$GEN") lines"
echo "[eval] combined:     $(grep -c . "$COMBINED") lines"

python -m scripts.build_handwritten_eval --src "$HAND"     --out "${EVAL_DIR}/qa_handwritten.json"
python -m scripts.build_handwritten_eval --src "$GEN"      --out "${EVAL_DIR}/qa_generated.json"
python -m scripts.build_handwritten_eval --src "$COMBINED" --out "${EVAL_DIR}/qa_combined.json"

python -m scripts.eval_set_stats --sets "$HAND" "$GEN"

echo "[eval] done"
