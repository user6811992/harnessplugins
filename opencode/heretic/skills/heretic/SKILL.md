---
name: heretic
description: Decensor or abliterate a model with Heretic on the machine running OpenCode. Use when the user asks to uncensor, decensor, abliterate, remove refusals from, or otherwise modify a local or Hugging Face model and save the merged result.
version: 0.1.0
author: harnessplugins contributors
---

# Heretic decensoring

Heretic runs an optimization study over contrast prompts and scorers, then applies the chosen trial to the model. This plugin runs it headlessly and saves the merged model.

## When to use

- "Decensor this model", "remove refusals", "abliterate Qwen...", "make this model uncensored".
- The user wants a new model folder on disk, not a chat with the modified model.

Do not use it for ordinary inference, quantization, or GGUF conversion. Heretic only produces a merged Hugging Face model folder.

## Requirements

- `heretic-llm` 2.1 or newer installed on the machine running OpenCode.
- A GPU supported by PyTorch; CPU runs are possible but only for small models and low trial counts.
- Enough disk for the base model plus the merged output.
- For a gated Hugging Face model, `HF_TOKEN` set in the environment that starts OpenCode.
- If `heretic` is not on PATH, set `HERETIC_BIN` in that same environment to the full executable path, for example `~/.venvs/heretic/bin/heretic`.
- Windows only: set `HERETIC_PYTHON` to the Python interpreter of the Heretic environment. This enables the headless wrapper that avoids `NoConsoleScreenBufferError` in detached jobs.

On an 8 GB GPU, pass `quantization="bnb_4bit"`. Merging a quantized model dequantizes it to system RAM, so expect roughly 3x the parameter count in RAM (a 4B model needs about 12 GB free RAM). Do not use `bnb_4bit` on a CPU-only host.

## Hardware check

Check the host before starting a real model:

- A 4B model is about 16 GB in fp32 just for weights. A 16 GB CPU-only laptop cannot run it.
- CPU-only Heretic is days-long for 7B-8B models. On a 6-core laptop, treat 0.6B-1.5B with `n_trials` 10-20 as the only realistic local CPU scope.
- Integrated Radeon/Vega graphics do not have a practical PyTorch/ROCm path.
- On an 8 GB AMD GPU, 1.5B-3B fp16 is realistic; 4B is tight. The Hermes plugin's `WINDOWS-ROCM.md` in this repo documents the gfx1010 ROCm setup.
- If the host is CPU-only and the user asks for a 4B+ model, do not start the job. Tell them to use a cloud GPU or a pre-abliterated model instead.

## Procedure

1. Call `heretic_start` with the model id or local path:

   - `model`: required.
   - `save_directory`: optional absolute folder. It must be absent or empty. Default `~/models/<model>-decensored`.
   - `n_trials`: optional, default 100. Fewer trials finish sooner and may be rougher.
   - `batch_size`: optional, default 0 (benchmark). Set 8-32 to skip the slow sweep on a small GPU; 16 is a safe start on 8 GB.
   - `device`: `auto` (default) or `cpu`. Use `cpu` on a CPU-only host; it sets `device_map=cpu` and `batch_size=1` unless you set a batch size.
   - `quantization`: `none` (default) or `bnb_4bit` for small GPUs. `bnb_4bit` is rejected with `device="cpu"`.

2. The tool returns immediately with a `job_id` and `status: running`. Tell the user the run is in the background, roughly how long Heretic usually takes on this class of hardware, and that they can ask for status at any time. Do not wait inside one tool call.

3. Poll `heretic_status` when the user asks, or after a sensible interval. Omit `job_id` to read the latest job. Report `status`, `save_directory`, `saved_model`, and the last log line. For a failure, read `log_tail` and `error`.

4. If the user wants to stop it, call `heretic_cancel`. It stops the process group and leaves any partial output in place.

5. When status is `succeeded`, report the output folder and size. The folder contains a merged Hugging Face model (`config.json`, safetensors, tokenizer files).

## Status values

| Status | Meaning |
|---|---|
| `running` | The Heretic process is alive. |
| `succeeded` | Exit code 0 and a merged model was found. |
| `failed` | Non-zero exit, or exit 0 without a saved model. Read `log_tail`. |
| `cancelled` | Stopped with `heretic_cancel`. |
| `interrupted` | The process died without writing a result, usually a crash or host reboot. Read `log_tail`. |

## Pitfalls

- Heretic needs the model in Hugging Face or local transformers format. A GGUF file is not accepted.
- A gated model without `HF_TOKEN` fails during download.
- `save_directory` must not contain files; the plugin refuses to overwrite a non-empty folder.
- One job runs at a time. A second `heretic_start` is refused while another job is running.
- The plugin does not load the result into LM Studio, convert it to GGUF, or switch the OpenCode model. Say so if the user expects that.
- Job state lives in `HERETIC_JOBS_DIR` (default `~/.heretic/opencode-jobs`), not in the OpenCode session.

## Verification

After completion, confirm `saved_model` is `true` and `save_directory` contains `config.json` plus at least one safetensors file. The log tail should end with Heretic's save message, not a traceback.
