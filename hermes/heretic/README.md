# hermes/heretic

Run [Heretic](https://github.com/p-e-w/heretic) decensoring/abliteration from Hermes Desktop or the Hermes CLI.

The plugin starts Heretic as a detached background job on the machine running Hermes, so the chat is not blocked for the 30-90+ minutes a run takes. It saves the merged Hugging Face model and exposes three tools:

| Tool | Purpose |
|---|---|
| `heretic_start` | Start a run. Returns a `job_id` immediately. |
| `heretic_status` | Read state, output folder, saved size, and the log tail. |
| `heretic_cancel` | Stop the process group, leaving partial output on disk. |

A bundled skill (`skill_view("heretic:heretic")`) explains the workflow to the agent.

## Scope

This plugin stops at a saved merged model folder. It does not convert to GGUF, import into LM Studio, start an inference server, or change the Hermes model.

## Requirements

- Hermes Agent 0.21.1 or newer.
- `heretic-llm` 2.1 or newer on the same machine as Hermes.
- A PyTorch-supported GPU. CPU is possible but only for small models and low trial counts.
- `HF_TOKEN` in `~/.hermes/.env` for gated Hugging Face models.

## Hardware reality

This plugin only orchestrates Heretic; it does not make the hardware faster.

| Host | Realistic Heretic workload |
|---|---|
| the laptop CPU, 16 GB RAM, CPU only | 0.6B-1.5B, `quantization="none"`, low `n_trials` (10-20). Expect hours. A 4B fp32 model needs ~16 GB just for weights. |
| integrated GPU (the laptop CPU) | Not practical: no useful PyTorch/ROCm path. |
| 8 GB AMD GPU (desktop) | 1.5B-3B fp16 via ROCm gfx1010 builds; 4B is tight. 4-bit needs a working ROCm bitsandbytes build. |
| Cloud NVIDIA GPU | 4B-8B reliably, typically under an hour. |

`quantization="bnb_4bit"` is a GPU load path. Do not use it on a CPU-only host.

**Windows + 8 GB AMD GPU:** TheRock's multi-arch ROCm wheels now expose gfx1010 to PyTorch through Adrenalin. The local setup used here is in [WINDOWS-ROCM.md](WINDOWS-ROCM.md).

Pre-abliterated uploads are a supply-chain risk. The recommended path builds from an official base model and keeps the weights self-generated; see [MODELS.md](MODELS.md), which picks `Qwen/Qwen3-4B-Instruct-2507` and includes the Heretic cloud command, GGUF conversion, and llama.cpp serving settings.

## Install on the Linux laptop

```bash
git clone https://github.com/<owner>/harnessplugins ~/harnessplugins
mkdir -p ~/.hermes/plugins/heretic
cp -r ~/harnessplugins/hermes/heretic/. ~/.hermes/plugins/heretic/
hermes plugins doctor ~/.hermes/plugins/heretic --ci
hermes plugins enable heretic
```

Or install the subdirectory directly from the private repo (Hermes can use your `gh` login):

```bash
hermes plugins install <owner>/harnessplugins/hermes/heretic --enable
```

Restart Hermes (or the gateway) after enabling. The tools then load in both Hermes Desktop and the CLI because both use the same gateway.

If you keep the plugin in a checkout and prefer a live link:

```bash
ln -s ~/harnessplugins/hermes/heretic ~/.hermes/plugins/heretic
```

Hermes does not track symlinked plugin directories for updates; pull the checkout yourself.

## Configuration

Set these in `~/.hermes/.env`:

| Variable | Default | Purpose |
|---|---|---|
| `HERETIC_BIN` | `heretic` on PATH | Full path to the Heretic executable, or a command name on PATH. |
| `HERETIC_PYTHON` | unset | Windows only: Python interpreter of the Heretic environment. Enables the headless wrapper that avoids `NoConsoleScreenBufferError` in detached jobs. |
| `HERETIC_JOBS_DIR` | `~/.heretic/hermes-jobs` | Job metadata, logs, and Heretic checkpoints. |

Example:

```dotenv
HERETIC_BIN=/home/<user>/.venvs/heretic/bin/heretic
HERETIC_JOBS_DIR=/home/<user>/.heretic/hermes-jobs
```

If Heretic is installed from your private fork:

```bash
cd ~/heretic
uv sync
# then point HERETIC_BIN at the venv's executable
```

## Usage

In Hermes Desktop or the CLI:

> Decensor Qwen/Qwen3-4B-Instruct-2507 with Heretic. Use 4-bit and save it under ~/models/qwen3-4b-uncensored.

The agent calls `heretic_start`, replies with the job id, and later calls `heretic_status` when you ask. You can also say "cancel the Heretic job".

Direct tool arguments for a small local CPU run:

```json
{
  "model": "Qwen/Qwen2.5-1.5B-Instruct",
  "save_directory": "/home/<user>/models/qwen2.5-1.5b-decensored",
  "n_trials": 10,
  "batch_size": 1,
  "device": "cpu",
  "quantization": "none"
}
```

For a 4B model on an 8 GB GPU, use `"device": "auto"`, `"quantization": "bnb_4bit"`, and `"batch_size": 16` to skip the automatic sweep.

## What Heretic is invoked with

```text
heretic --model <model> \
  --model-action save \
  --save-directory <dir> \
  --export-strategy merge \
  --trial-index 0 \
  --checkpoint-action restart \
  --n-trials <n> \
  --quantization <none|bnb_4bit>
```

With `device="cpu"`, it also passes `--device-map cpu --batch-size 1`.

`--trial-index 0` picks the first trial on the Pareto front. `--checkpoint-action restart` keeps each job independent; job state is under `HERETIC_JOBS_DIR/<job_id>/`.

## Job files

```text
~/.heretic/hermes-jobs/<job_id>/
├── job.json        # model, pid, output folder, start time
├── command.json    # exact Heretic argv
├── result.json     # exit code, duration, cancel marker
├── heretic.log     # stdout/stderr
└── checkpoints/    # Heretic study checkpoint
```

`heretic_status` returns only the tail of the log, not the whole file.

## Test

The tests use a fake Heretic executable and do not need a GPU:

```bash
cd ~/harnessplugins/hermes/heretic
python3 -m unittest discover -s tests -v
```

## Limits

- One job at a time, because Heretic saturates the GPU.
- No automatic resume after a host reboot. Start a new job; the old job is reported as `interrupted`.
- No GGUF export or LM Studio import.
- `save_directory` must be empty or absent; the plugin refuses to overwrite files.

## License

AGPL-3.0-or-later, matching Heretic.
