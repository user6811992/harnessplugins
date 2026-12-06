# Model choice for the 16 GB laptop

Target machine: 16 GB CPU-only laptop, Linux, llama.cpp backend.

## Recommendation

**`Qwen/Qwen3-4B-Instruct-2507`**

| Property | Value |
|---|---|
| License | Apache 2.0 |
| Parameters | 4.0B |
| Native context | 262,144 tokens; no YaRN needed for Hermes 64K |
| Strengths | instruction following, reasoning, tool use; non-thinking, so no reasoning-token overhead |
| Heretic support | Qwen3 dense is supported; Heretic's own README uses this model |
| Pinned revision | `cdbee75f17c01a7cc42f958dc650907174af0554` |

At 64K context with Q4_K_M weights and Q8 KV cache, it needs roughly:

- weights: ~2.4 GB
- KV cache: ~4.8 GB
- runtime/context buffers: ~1 GB
- total: **~8 GB**

That fits 16 GB with room for the OS. Expect roughly 5-10 tokens/s on the 6-core CPU; the integrated GPU via Vulkan may be faster for prompt processing, so test both `-ngl 0` and `-ngl 99`.

## Why not a 4B Heretic run on the laptop

Heretic needs the model in fp32 on CPU: about 16 GB for 4B weights before activations, datasets, and residual buffers. That does not fit in 16 GB. CPU Heretic is also orders of magnitude slower than GPU; reports put small-model studies at days.

Run Heretic for this model on a rented NVIDIA GPU with **16 GB+ VRAM and 32 GB+ RAM**. A 24 GB card (3090/4090) is comfortable. Heretic's README quotes 30-40 minutes for Qwen3-4B on an RTX 3090; 50 trials is roughly half that.

On this Windows desktop, the TheRock gfx1010 ROCm wheels work through Adrenalin. 4B loads in 4-bit at 2.5 GB VRAM; see [WINDOWS-ROCM.md](WINDOWS-ROCM.md). That card is much slower than a 3090: expect several hours for 50 trials, not 20-40 minutes.

## Heretic on the cloud GPU

The repo includes a one-shot runner. On the GPU box:

```bash
git clone https://github.com/<owner>/harnessplugins
bash harnessplugins/hermes/heretic/scripts/cloud_run.sh \
  Qwen/Qwen3-4B-Instruct-2507 \
  ~/models/qwen3-4b-decensored \
  50
```

From the laptop, download the result:

```bash
rsync -avP <gpu-host>:~/models/qwen3-4b-decensored ./
```

`QUANTIZATION=bnb_4bit` is available for a 16 GB card, but merging then needs ~12 GB system RAM. `TRIAL_INDEX=0` is the default; see the trial-selection note below.

Manual equivalent, if you prefer to manage the environment:

```bash
python3 -m venv ~/heretic-venv
source ~/heretic-venv/bin/activate
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
pip install -U heretic-llm

heretic \
  --model Qwen/Qwen3-4B-Instruct-2507 \
  --model-commit cdbee75f17c01a7cc42f958dc650907174af0554 \
  --model-action save \
  --save-directory ~/models/qwen3-4b-decensored \
  --export-strategy merge \
  --trial-index 0 \
  --checkpoint-action restart \
  --n-trials 50 \
  --batch-size 16
```

On a 24 GB card use `--quantization none` (the default) and omit or raise `--batch-size`. On a 16 GB card, `--quantization bnb_4bit` may be needed; merging then needs roughly 12 GB of system RAM. On an 8 GB card, 4-bit is required and `--batch-size 16` avoids a long automatic sweep.

### Reselecting a trial from a finished run

Heretic's checkpoint settings override a new `--trial-index` when you continue a
finished study. Use the headless wrapper's force variable instead:

```bash
HERETIC_FORCE_TRIAL_INDEX=3 \
python heretic_headless.py \
  --model Qwen/Qwen3-4B-Instruct-2507 \
  --model-action save \
  --save-directory ~/models/qwen3-4b-trial43 \
  --export-strategy merge \
  --trial-index 3 \
  --checkpoint-action continue \
  --study-checkpoint-dir <old-job>/checkpoints \
  --n-trials 50 \
  --quantization bnb_4bit \
  --batch-size 16
```

`trial_index` is the position in the sorted Pareto front: `0` is the lowest
refusal count and usually the highest KL divergence. The wrapper is used
automatically on Windows when `HERETIC_PYTHON` is set.

### Trial selection matters

`--trial-index 0` is the first trial on the Pareto front, which is usually the **most aggressive** end: few refusals, but the highest KL divergence and the most capability damage. The best model is usually a trial with refusals below 10 and the **lowest KL divergence** among those.

For a quality model, run Heretic interactively (drop the `--trial-index` and `--model-action` flags) and pick from the printed Pareto front. The plugin's automated default is trial 0; if you use it, inspect the log's Pareto front afterward before treating the model as final.

## Convert to GGUF on the laptop

A 4B f16 conversion is about 8 GB and fits in 16 GB if you close other applications. If it runs out of memory, do the conversion on the cloud box or desktop and download only the Q4 file.

```bash
cd ~/llama.cpp

python3 convert_hf_to_gguf.py \
  ~/models/qwen3-4b-decensored \
  --outfile ~/models/qwen3-4b-decensored-f16.gguf \
  --outtype f16

./build/bin/llama-quantize \
  ~/models/qwen3-4b-decensored-f16.gguf \
  ~/models/qwen3-4b-decensored-Q4_K_M.gguf \
  Q4_K_M
```

## Serve with llama.cpp on the laptop

The repo has a ready wrapper:

```bash
LLAMA_SERVER=~/llama.cpp/build/bin/llama-server \
  bash harnessplugins/hermes/heretic/scripts/serve_laptop.sh \
  ~/models/qwen3-4b-decensored-Q4_K_M.gguf
```

Then smoke-test it:

```bash
bash harnessplugins/hermes/heretic/scripts/test_server.sh
```

Manual equivalent:

```bash
./build/bin/llama-server \
  -m ~/models/qwen3-4b-decensored-Q4_K_M.gguf \
  --alias qwen3-4b-decensored \
  --ctx-size 65536 \
  --parallel 1 \
  --cache-type-k q8_0 \
  --cache-type-v q8_0 \
  --flash-attn on \
  --jinja \
  --threads 6 \
  --host 127.0.0.1 \
  --port 8080
```

- `--parallel 1` is important: multiple slots would divide the 64K window and Hermes requires 64K per session.
- `--jinja` enables the model's tool-calling template.
- If your llama.cpp build rejects `--flash-attn on`, drop it and use the default f16 KV cache. That raises the KV cache to ~9 GB; it still fits on the laptop, but not on the 8 GB desktop GPU.
- For the integrated GPU, build llama.cpp with `-DGGML_VULKAN=ON` and try `-ngl 99`. Compare with `-ngl 0`; shared-memory iGPUs are often not faster.

## Hermes provider

```yaml
providers:
  llamacpp:
    base_url: http://127.0.0.1:8080/v1
    model: qwen3-4b-decensored
model:
  provider: llamacpp
  default: qwen3-4b-decensored
```

If the server runs on the Windows desktop instead, use its Tailscale URL in `base_url`.

## Desktop 8 GB AMD GPU option

llama.cpp's Vulkan backend works through Adrenalin; no ROCm is needed. At 64K, use Q4 KV cache to fit 8 GB:

```bash
llama-server \
  -m qwen3-4b-decensored-Q4_K_M.gguf \
  --alias qwen3-4b-decensored \
  --ctx-size 65536 \
  --parallel 1 \
  --cache-type-k q4_0 \
  --cache-type-v q4_0 \
  --flash-attn on \
  --jinja \
  -ngl 99 \
  --host 0.0.0.0 \
  --port 8080
```

Q4 KV is a quality trade-off; Q8 KV at 64K needs ~4.8 GB and will not fit alongside the model on 8 GB. This is only for inference; Heretic still needs a PyTorch CUDA cloud GPU.

## Local CPU fallback

If you refuse cloud entirely, the only realistic Heretic targets are:

| Model | 64K KV q8 | Q4 weights | Laptop total | Heretic CPU | Quality |
|---|---|---|---|---|---|
| `Qwen/Qwen3-1.7B` | ~3.5 GB | ~1.0 GB | ~5 GB | days | best small agent model here |
| `Qwen/Qwen2.5-1.5B-Instruct` | ~0.9 GB | ~0.9 GB | ~2 GB | days | lighter, weaker tool use |
| `Qwen/Qwen3-0.6B` | ~3.5 GB | ~0.4 GB | ~4 GB | hours-days | test only |

Use the plugin with `device: "cpu"`, `n_trials: 10`, `quantization: "none"`. Do not expect a good Hermes brain from these; the 4B cloud run is the quality path.

## Security notes

- Use the official Qwen repo and pin the commit shown above.
- Heretic saves safetensors; avoid models that require `trust_remote_code`.
- Prefer self-generated weights over random "uncensored" uploads, which is the reason for this pipeline.
- Verify the cloud host and download over SSH/rsync; the provider can see the model either way.
