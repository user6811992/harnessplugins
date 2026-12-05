#!/usr/bin/env bash
# Run Heretic on a cloud NVIDIA GPU and save the merged model.
# Usage: bash cloud_run.sh [model] [output_dir] [n_trials]
# Requires: Linux, Python 3.10+, NVIDIA GPU with CUDA.
set -euo pipefail

MODEL="${1:-Qwen/Qwen3-4B-Instruct-2507}"
OUT="${2:-$HOME/models/qwen3-4b-decensored}"
TRIALS="${3:-50}"
TRIAL_INDEX="${TRIAL_INDEX:-0}"
MODEL_COMMIT="${MODEL_COMMIT:-}"
QUANTIZATION="${QUANTIZATION:-}"
VENV="${HERETIC_VENV:-$HOME/.venvs/heretic}"
HERETIC_PIP="${HERETIC_PIP:-heretic-llm}"

if [ "$MODEL" = "Qwen/Qwen3-4B-Instruct-2507" ] && [ -z "$MODEL_COMMIT" ]; then
  MODEL_COMMIT="cdbee75f17c01a7cc42f958dc650907174af0554"
fi

if ! command -v nvidia-smi >/dev/null 2>&1; then
  echo "error: nvidia-smi not found; this needs an NVIDIA CUDA GPU" >&2
  exit 1
fi
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader

if [ -d "$OUT" ] && [ -n "$(ls -A "$OUT" 2>/dev/null)" ]; then
  echo "error: output directory is not empty: $OUT" >&2
  exit 1
fi
mkdir -p "$OUT"

if [ ! -x "$VENV/bin/heretic" ]; then
  python3 -m venv "$VENV"
  "$VENV/bin/pip" install -U pip
  "$VENV/bin/pip" install torch torchvision
  "$VENV/bin/pip" install -U "$HERETIC_PIP"
fi

"$VENV/bin/python" - <<'PY'
import torch
print(f"torch {torch.__version__} cuda={torch.cuda.is_available()}")
if not torch.cuda.is_available():
    raise SystemExit("error: PyTorch cannot see CUDA; install a CUDA build before running")
PY

ARGS=(
  --model "$MODEL"
  --model-action save
  --save-directory "$OUT"
  --export-strategy merge
  --trial-index "$TRIAL_INDEX"
  --checkpoint-action restart
  --n-trials "$TRIALS"
)
if [ -n "$MODEL_COMMIT" ]; then
  ARGS+=(--model-commit "$MODEL_COMMIT")
fi
if [ -n "$QUANTIZATION" ]; then
  ARGS+=(--quantization "$QUANTIZATION")
fi

echo "Running Heretic: $MODEL -> $OUT ($TRIALS trials, trial_index=$TRIAL_INDEX)"
echo "From your laptop, download with: rsync -avP <user>@$(hostname):$OUT ./"
"$VENV/bin/heretic" "${ARGS[@]}"

echo
echo "Saved merged model to $OUT"
