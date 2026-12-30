#!/bin/sh
set -eu
mkdir -p runs/v2
cat data/eval/handwritten_questions.jsonl data/eval/generated_questions.jsonl > runs/v2/combined.jsonl
python -m scripts.build_handwritten_eval
python -m scripts.build_handwritten_eval --src data/eval/generated_questions.jsonl --out runs/v2/generated.json
python -m scripts.build_handwritten_eval --src runs/v2/combined.jsonl --out runs/v2/combined.json
python -m scripts.eval_set_stats
