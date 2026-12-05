#!/usr/bin/env bash
# Smoke-test an OpenAI-compatible llama-server endpoint.
set -euo pipefail

BASE="${BASE:-http://127.0.0.1:8080}"
MODEL="${MODEL:-qwen3-4b-decensored}"

echo "Models:"
curl -fsS "$BASE/v1/models" | python3 -m json.tool

echo
echo "Chat:"
curl -fsS "$BASE/v1/chat/completions" \
  -H 'Content-Type: application/json' \
  -d "{\"model\":\"$MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"Reply with exactly: OK\"}],\"max_tokens\":8,\"temperature\":0}" \
  | python3 -m json.tool
