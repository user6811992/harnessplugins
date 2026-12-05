#!/usr/bin/env bash
# Serve the decensored GGUF with llama.cpp.
# Laptop defaults: CPU, 64K context, Q8 KV, 6 threads.
# Desktop Vulkan example:
#   KV_TYPE=q4_0 NGL=99 HOST=0.0.0.0 ./serve_laptop.sh
set -euo pipefail

MODEL="${1:-$HOME/models/qwen3-4b-decensored-Q4_K_M.gguf}"
ALIAS="${ALIAS:-qwen3-4b-decensored}"
CTX="${CTX:-65536}"
THREADS="${THREADS:-6}"
NGL="${NGL:-0}"
KV_TYPE="${KV_TYPE:-q8_0}"
FLASH_ATTN="${FLASH_ATTN:-on}"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8080}"
LLAMA_SERVER="${LLAMA_SERVER:-llama-server}"

if [ ! -f "$MODEL" ]; then
  echo "error: model not found: $MODEL" >&2
  exit 1
fi

exec "$LLAMA_SERVER" \
  -m "$MODEL" \
  --alias "$ALIAS" \
  --ctx-size "$CTX" \
  --parallel 1 \
  --cache-type-k "$KV_TYPE" \
  --cache-type-v "$KV_TYPE" \
  --flash-attn "$FLASH_ATTN" \
  --jinja \
  --threads "$THREADS" \
  -ngl "$NGL" \
  --host "$HOST" \
  --port "$PORT"
