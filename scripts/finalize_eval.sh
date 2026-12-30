#!/bin/sh
set -eu
k=5
if [ "${1:-}" = "--k" ]; then k="${2:?required}"; fi
bash scripts/build_combined_eval.sh
for dataset in manual combined; do
  out=runs/v2/$dataset
  for script in error_analysis latency_benchmark decide_components calibrate_gate; do
    python -m scripts.$script --eval "$out.json" --out-dir "$out" --k "$k"
  done
  python -m scripts.ablation --eval "$out.json" --out-dir "$out" --ks 1 3 5 10
done
