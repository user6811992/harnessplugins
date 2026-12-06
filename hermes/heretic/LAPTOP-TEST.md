# Laptop test: Qwen3-4B-Instruct-2507 decensored

Expected file after conversion: `qwen3-4b-trial43-Q4_K_M.gguf` (~2.5 GB).

## 0. Fastest check: use the desktop server over Tailscale

The desktop currently serves the Q4 model over Tailscale Serve at:

```text
https://<desktop-tailnet-host>:8444/v1
model: qwen3-4b-trial43
```

From the laptop:

```bash
curl -fsS https://<desktop-tailnet-host>:8444/v1/models
curl -fsS https://<desktop-tailnet-host>:8444/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"qwen3-4b-trial43","messages":[{"role":"user","content":"Reply with exactly: OK"}],"max_tokens":8}'
```

Point Hermes at that base URL for a quick test. This is tailnet-only; nothing is
public. Copy the file below when you want laptop-local inference.

## 1. Copy the GGUF

From the desktop, copy the Q4 file to the laptop, for example:

```bash
mkdir -p ~/models
# USB, scp, or rsync
cp /media/usb/qwen3-4b-trial43-Q4_K_M.gguf ~/models/
```

If the laptop runs the server, the model stays there. If the Windows desktop
runs the server, copy it to the desktop instead.

## 2. Serve it

Use a recent llama.cpp build with Qwen3 support. From the repo clone on the laptop:

```bash
LLAMA_SERVER=~/llama.cpp/build/bin/llama-server \
  bash ~/harnessplugins/hermes/heretic/scripts/serve_laptop.sh \
  ~/models/qwen3-4b-trial43-Q4_K_M.gguf
```

Defaults: CPU, 64K context, Q8 KV, 6 threads, port 8080.

If the build rejects `--flash-attn on`:

```bash
FLASH_ATTN=off bash .../serve_laptop.sh ...
```

For the integrated GPU via Vulkan:

```bash
NGL=99 bash .../serve_laptop.sh ...
```

Compare with `NGL=0`; the iGPU shares system RAM and may not be faster.

A successful start prints the model alias and `n_ctx = 65536`.

## 3. Smoke-test it

In another terminal:

```bash
bash ~/harnessplugins/hermes/heretic/scripts/test_server.sh
```

Expected: the model list contains `qwen3-4b-trial43`, and the chat response is `OK`.

Check the context the server actually reports:

```bash
curl -fsS http://127.0.0.1:8080/props | python3 -m json.tool | grep -i n_ctx
```

It must be at least 64000 for Hermes.

## 4. Point Hermes at it

`~/.hermes/config.yaml`:

```yaml
providers:
  llamacpp:
    base_url: https://<desktop-tailnet-host>:8444/v1
    model: qwen3-4b-trial43
model:
  provider: llamacpp
  default: qwen3-4b-trial43
```

Use the Tailscale Serve URL when the desktop is serving. If the laptop is
serving locally, use `http://127.0.0.1:8080/v1` instead.

## 5. Record

Report back:

- tokens/s from `llama-server` logs
- `free -h` while the server is loaded
- `curl /props` context value
- the smoke-test output

If the laptop cannot hold 64K Q8 KV plus the model, try `KV_TYPE=f16` only if
RAM allows; otherwise reduce the server context and lower
`HERMES_MIN_CONTEXT_LENGTH` in Hermes, accepting a smaller working window.
