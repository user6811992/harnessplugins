# opencode/heretic

Run [Heretic](https://github.com/p-e-w/heretic) decensoring/abliteration from OpenCode.

The plugin starts Heretic as a detached background job on the machine running OpenCode, so the chat is not blocked for the 30-90+ minutes a run takes. It saves the merged Hugging Face model and exposes three tools:

| Tool | Purpose |
|---|---|
| `heretic_start` | Start a run. Returns a `job_id` immediately. |
| `heretic_status` | Read state, output folder, saved size, and the log tail. |
| `heretic_cancel` | Stop the process group, leaving partial output on disk. |

A bundled `heretic` skill explains the workflow to the agent.

## Scope

This plugin stops at a saved merged model folder. It does not convert to GGUF, import into LM Studio, start an inference server, or change the OpenCode model.

## Requirements

- OpenCode V2 (the `@opencode/plugin` API).
- `heretic-llm` 2.1 or newer on the same machine as OpenCode.
- A PyTorch-supported GPU. CPU is possible but only for small models and low trial counts.
- Node.js or Bun on PATH for the detached job runner, or set `HERETIC_RUNTIME`.
- `HF_TOKEN` in the environment that starts OpenCode for gated Hugging Face models.
- Windows only: `HERETIC_PYTHON` set to the Heretic environment's Python for the headless wrapper.

## Install

Keep the plugin in this checkout and add the directory to OpenCode's config:

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "plugins": ["<path-to-harnessplugins>/opencode/heretic"]
}
```

Use the global config (`~/.config/opencode/opencode.json`) or a project config (`.opencode/opencode.json`). A local plugin path must name a directory. Forward slashes work on Windows.

Or copy the folder into a project's plugin directory:

```powershell
New-Item -ItemType Directory -Force "$HOME\.config\opencode\plugins" | Out-Null
Copy-Item -Recurse .\opencode\heretic "$HOME\.config\opencode\plugins\heretic"
```

For a live link on Windows, create a junction instead of copying:

```powershell
New-Item -ItemType Junction -Path "$HOME\.config\opencode\plugins\heretic" `
  -Target "<path-to-harnessplugins>\opencode\heretic"
```

Verify and reload:

```powershell
opencode plugin list
opencode reload
```

OpenCode loads the plugin live; `/reload` forces a full reload if the new tools do not appear.

## Configuration

These environment variables belong to the process that starts OpenCode:

| Variable | Default | Purpose |
|---|---|---|
| `HERETIC_BIN` | `heretic` on PATH | Full path to the Heretic executable, or a command name on PATH. |
| `HERETIC_PYTHON` | unset | Windows only: Python interpreter of the Heretic environment. Enables the headless wrapper that avoids `NoConsoleScreenBufferError` in detached jobs. |
| `HERETIC_JOBS_DIR` | `~/.heretic/opencode-jobs` | Job metadata, logs, and Heretic checkpoints. |
| `HERETIC_RUNTIME` | Node/Bun on PATH | Override the JavaScript runtime used for the detached runner. |
| `HF_TOKEN` | unset | Hugging Face token for gated base models. |

Example:

```dotenv
HERETIC_BIN=%USERPROFILE%\.venvs\heretic\Scripts\heretic.exe
HERETIC_PYTHON=%USERPROFILE%\.venvs\heretic\Scripts\python.exe
HERETIC_JOBS_DIR=%USERPROFILE%\.heretic\opencode-jobs
```

If Heretic is installed from the private fork:

```powershell
cd C:\path\to\heretic
uv sync
# point HERETIC_BIN at the venv's heretic.exe
```

## Usage

In OpenCode:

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
~/.heretic/opencode-jobs/<job_id>/
â”œâ”€â”€ job.json        # model, pid, output folder, start time
â”œâ”€â”€ command.json    # exact Heretic argv
â”œâ”€â”€ result.json     # exit code, duration, cancel marker
â”œâ”€â”€ heretic.log     # stdout/stderr
â””â”€â”€ checkpoints/    # Heretic study checkpoint
```

`heretic_status` returns only the tail of the log, not the whole file.

## Test

The tests use a fake Heretic executable and do not need a GPU:

```powershell
cd <path-to-harnessplugins>\opencode\heretic
node --test tests/jobs.test.mjs tests/register.test.mjs
```

## Limits

- One job at a time, because Heretic saturates the GPU.
- No automatic resume after a host reboot. Start a new job; the old job is reported as `interrupted`.
- No GGUF export or LM Studio import.
- `save_directory` must be empty or absent; the plugin refuses to overwrite files.
- The detached runner requires Node.js or Bun. Set `HERETIC_RUNTIME` when OpenCode's own runtime is not a standalone Node/Bun binary.

## Hardware

See the Hermes plugin's [hardware notes](../hermes/heretic/README.md#hardware-reality) and [Windows ROCm setup](../hermes/heretic/WINDOWS-ROCM.md) for the 8 GB AMD GPU / gfx1010 path.

## License

AGPL-3.0-or-later, matching Heretic.
