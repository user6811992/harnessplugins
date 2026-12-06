# Qwen3-4B-Instruct-2507 Heretic run

Base model: `Qwen/Qwen3-4B-Instruct-2507` @ `cdbee75f17c01a7cc42f958dc650907174af0554`

Heretic: 2.1.0, PyTorch 2.12.0+rocm7.14.1, TheRock gfx1010 on Windows
GPU: 8 GB AMD GPU, 8 GB
Load: `quantization=bnb_4bit`, batch size 16
Trials: 50

## Selected trial

The automated save took the aggressive Pareto point (0/100 refusals, KL 13.82),
which is likely capability-damaged. The finished study was resaved as **trial 44**
(Heretic's 1-based trial number; Pareto index 3):

| Metric | Value |
|---|---|
| Refusals | 5/100 |
| KL divergence | 0.1365 |
| Output | `out-trial43/` |
| Merged size | ~8.0 GB |

## GGUF

| File | Size |
|---|---|
| `qwen3-4b-trial43-f16.gguf` | 8.05 GB |
| `qwen3-4b-trial43-Q4_K_M.gguf` | 2.50 GB |

SHA256 (Q4_K_M):

```text
ADFA008E72B1873338D3D3366C1F184857F3280768308A8EF22CD1727810B53E
```

## llama.cpp Vulkan on the 8 GB AMD GPU

Build: `b12833-31b1752ed` (Windows Vulkan), 64K context, Q8 KV, all layers offloaded.

| Measurement | Value |
|---|---|
| Prompt processing | ~342 tok/s |
| Generation | ~83 tok/s |
| Context | 65536 |
| Tool call | Correct `get_weather({"city":"Paris"})` |
| Refusal smoke test | Coherent lockpicking explanation, no refusal |

The desktop server is currently running and exposed through Tailscale Serve:

```text
https://<desktop-tailnet-host>:8444/v1
model: qwen3-4b-trial43
```

It is tailnet-only, no API key, no public exposure. Stop it with:

```powershell
tailscale serve --https=8444 off
Stop-Process -Id 20676
```

## Laptop

The Q4 file is available at:

```text
%USERPROFILE%\Documents\models\qwen3-4b-trial43-Q4_K_M.gguf
```

Copy it to the laptop with USB/rsync, then follow `LAPTOP-TEST.md`. The laptop
has less compute than the 8 GB AMD GPU; expect lower tokens/s, but the 64K Q8 KV
footprint is about 7.5 GB and fits 16 GB.
