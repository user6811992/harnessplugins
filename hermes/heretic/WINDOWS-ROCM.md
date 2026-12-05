# 8 GB AMD GPU on Windows via TheRock ROCm

Old official ROCm does not support RDNA1. AMD's TheRock multi-arch builds do:
the index publishes Windows `gfx1010` wheels for the RX 5700 / 8 GB AMD GPU. This
lets PyTorch see the card through Adrenalin; no Linux install is needed.

This is still an experimental path. It was verified locally with:

- Windows 11, Adrenalin 32.0.21045.29003
- 8 GB AMD GPU, 8 GB
- `torch 2.12.0+rocm7.14.1` from `repo.amd.com/rocm/whl-multi-arch`
- `heretic-llm 2.1.0`

## Install

```powershell
python -m venv C:\heretic-rocm
C:\heretic-rocm\Scripts\python -m pip install -U pip
C:\heretic-rocm\Scripts\pip install --index-url https://repo.amd.com/rocm/whl-multi-arch/ `
  "torch[device-gfx1010]" "torchvision[device-gfx1010]"
C:\heretic-rocm\Scripts\pip install -U heretic-llm
```

Verify:

```powershell
C:\heretic-rocm\Scripts\python -c "import torch; print(torch.__version__); print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0))"
```

Expected:

```text
2.12.0+rocm7.14.1
True
8 GB AMD GPU
```

## Point the plugin at it

In `~/.hermes/.env`:

```dotenv
HERETIC_BIN=C:\heretic-rocm\Scripts\heretic.exe
HERETIC_PYTHON=C:\heretic-rocm\Scripts\python.exe
```

`HERETIC_PYTHON` enables `heretic_headless.py`, which stubs `questionary` so a
detached job does not fail with `NoConsoleScreenBufferError` on Windows.

## 8 GB limits

- A 4B model in fp16 needs ~8 GB just for weights, so it cannot be fully
  resident. Use `quantization="bnb_4bit"`; the model then fits.
- `bitsandbytes` prints a ROCm architecture detection warning on Windows, but
  4-bit linear layers work on gfx1010. Verify before a long run.
- Merging a 4-bit model dequantizes it to system RAM. This desktop has 32 GB,
  which is enough for 4B; a 16 GB machine is not.
- Start with a 0.5B/0.6B run to validate the environment, then run 4B.

## Smoke test

```powershell
$env:HERETIC_BIN="C:\heretic-rocm\Scripts\heretic.exe"
$env:HERETIC_PYTHON="C:\heretic-rocm\Scripts\python.exe"
```

Then call `heretic_start` with `n_trials: 1` and a small model. A successful run
ends with `saved_model: true`.
