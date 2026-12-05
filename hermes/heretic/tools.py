"""Heretic Hermes plugin: headless, detached decensoring jobs."""

from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

if os.name == "nt":
    import msvcrt
else:
    import fcntl

JOBS_ROOT = Path(
    os.environ.get("HERETIC_JOBS_DIR", Path.home() / ".heretic" / "hermes-jobs")
).expanduser()
LOG_TAIL_BYTES = 16000
JOB_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_CHILDREN: dict[int, subprocess.Popen[Any]] = {}
_CHILDREN_LOCK = threading.Lock()


def _dumps(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False)


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write_json(path: Path, payload: Any) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _job_dir(job_id: str) -> Path:
    if not isinstance(job_id, str) or not JOB_RE.match(job_id):
        raise ValueError(f"invalid job id: {job_id!r}")
    root = JOBS_ROOT.resolve()
    path = (root / job_id).resolve()
    if path.parent != root:
        raise ValueError(f"invalid job id: {job_id!r}")
    return path


@contextlib.contextmanager
def _jobs_lock():
    """Serialize job creation across Hermes processes for the one-job limit."""
    JOBS_ROOT.mkdir(parents=True, exist_ok=True)
    lock_path = JOBS_ROOT / ".lock"
    with lock_path.open("a+", encoding="utf-8") as handle:
        if os.name == "nt":
            handle.seek(0)
            if handle.tell() == 0 or handle.read(1) == b"":
                handle.write("\0")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _group_alive(pgid: int) -> bool:
    """True if any process remains in a POSIX process group."""
    if os.name != "posix" or pgid <= 0:
        return True
    try:
        os.killpg(pgid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _jobs() -> list[dict[str, Any]]:
    if not JOBS_ROOT.is_dir():
        return []
    jobs = []
    for child in JOBS_ROOT.iterdir():
        if not child.is_dir():
            continue
        job = _read_json(child / "job.json")
        if isinstance(job, dict) and isinstance(job.get("job_id"), str):
            jobs.append(job)
    return jobs


def _latest_job() -> dict[str, Any] | None:
    jobs = _jobs()
    if not jobs:
        return None
    return max(jobs, key=lambda job: job.get("started_at") or 0)


def _select_job(job_id: Any) -> dict[str, Any] | None:
    if job_id:
        job = _read_json(_job_dir(str(job_id)) / "job.json")
        if not isinstance(job, dict):
            raise ValueError(f"job not found: {job_id}")
        return job
    return _latest_job()


def _reap(pid: int) -> None:
    with _CHILDREN_LOCK:
        child = _CHILDREN.pop(pid, None)
    if child is not None:
        try:
            child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    with _CHILDREN_LOCK:
        child = _CHILDREN.get(pid)
    if child is not None and child.poll() is not None:
        with _CHILDREN_LOCK:
            _CHILDREN.pop(pid, None)
        return False
    if os.name == "nt":
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _model_saved(job: dict[str, Any]) -> bool:
    save_directory = job.get("save_directory")
    if not isinstance(save_directory, str) or not save_directory:
        return False
    folder = Path(save_directory)
    if not (folder / "config.json").is_file():
        return False
    try:
        return any(
            child.is_file()
            and child.suffix.lower() in {".safetensors", ".bin", ".gguf"}
            and child.stat().st_size > 0
            for child in folder.rglob("*")
        )
    except OSError:
        return False


def _saved_size(job: dict[str, Any]) -> int:
    save_directory = job.get("save_directory")
    if not isinstance(save_directory, str) or not save_directory:
        return 0
    total = 0
    try:
        for child in Path(save_directory).rglob("*"):
            if child.is_file():
                try:
                    total += child.stat().st_size
                except OSError:
                    pass
    except OSError:
        pass
    return total


def _derive_status(job: dict[str, Any]) -> str:
    result = _read_json(_job_dir(job["job_id"]) / "result.json")
    if isinstance(result, dict):
        if result.get("cancelled"):
            return "cancelled"
        if result.get("exit_code") == 0:
            return "succeeded" if _model_saved(job) else "failed"
        return "failed"
    if _pid_alive(int(job.get("pid") or 0)):
        return "running"
    started = job.get("started_at")
    if not job.get("pid") and isinstance(started, (int, float)) and time.time() - started < 30:
        return "running"
    return "interrupted"


def _active_job() -> dict[str, Any] | None:
    for job in sorted(_jobs(), key=lambda item: item.get("started_at") or 0, reverse=True):
        if _derive_status(job) == "running":
            return job
    return None


def _tail(path: Path, max_bytes: int) -> str:
    try:
        with path.open("rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            handle.seek(max(0, size - max_bytes))
            data = handle.read()
    except OSError:
        return ""
    text = data.decode("utf-8", "replace")
    text = ANSI_RE.sub("", text)
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _last_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1][-500:] if lines else ""


def _slug(model: str) -> str:
    name = re.split(r"[\\/]", model.rstrip("\\/"))[-1]
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-")
    return (name or "model")[:64]


def _default_save_directory(model: str) -> Path:
    base = Path.home() / "models"
    folder = base / f"{_slug(model)}-decensored"
    if folder.exists():
        folder = base / f"{_slug(model)}-decensored-{datetime.now():%Y%m%d-%H%M%S}"
    return folder


def _resolve_save_directory(value: Any, model: str) -> Path:
    raw = str(value).strip() if value else ""
    if raw:
        folder = Path(raw).expanduser()
        if not folder.is_absolute():
            raise ValueError("save_directory must be an absolute path")
    else:
        folder = _default_save_directory(model)
    folder = folder.resolve()
    if folder.exists():
        if not folder.is_dir():
            raise ValueError(f"save_directory is not a directory: {folder}")
        if any(folder.iterdir()):
            raise ValueError(f"save_directory is not empty: {folder}")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _heretic_command() -> list[str]:
    raw = str(os.environ.get("HERETIC_BIN") or "heretic").strip()
    found = shutil.which(raw)
    if found:
        return [found]
    path = Path(raw).expanduser()
    if path.is_file():
        return [str(path.resolve())]
    raise ValueError(
        f"Heretic executable not found: {raw}. Install heretic-llm or set HERETIC_BIN "
        "to the full path of the heretic executable."
    )


def _validate_model(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("model is required")
    model = value.strip()
    if model.startswith("-"):
        raise ValueError("model must be a Hugging Face id or path, not a flag")
    if len(model) > 500:
        raise ValueError("model is too long")
    return model


def _validate_n_trials(value: Any) -> int:
    try:
        trials = int(value)
    except (TypeError, ValueError):
        raise ValueError("n_trials must be an integer") from None
    if not 1 <= trials <= 10000:
        raise ValueError("n_trials must be between 1 and 10000")
    return trials


def _validate_device(value: Any) -> str:
    device = str(value or "auto")
    if device not in {"auto", "cpu"}:
        raise ValueError("device must be 'auto' or 'cpu'")
    return device


def _validate_quantization(value: Any) -> str:
    quantization = str(value or "none")
    if quantization not in {"none", "bnb_4bit"}:
        raise ValueError("quantization must be 'none' or 'bnb_4bit'")
    return quantization


def _validate_tail_lines(value: Any) -> int:
    try:
        lines = int(value)
    except (TypeError, ValueError):
        raise ValueError("tail_lines must be an integer") from None
    if not 1 <= lines <= 200:
        raise ValueError("tail_lines must be between 1 and 200")
    return lines


def _new_job_id(model: str) -> str:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"{stamp}-{_slug(model)[:48]}-{secrets.token_hex(2)}"


def _iso(timestamp: Any) -> str | None:
    if not isinstance(timestamp, (int, float)):
        return None
    return datetime.fromtimestamp(timestamp).astimezone().isoformat(timespec="seconds")


def _elapsed(job: dict[str, Any], result: dict[str, Any]) -> int | None:
    started = job.get("started_at")
    if not isinstance(started, (int, float)):
        return None
    finished = result.get("finished_at")
    if not isinstance(finished, (int, float)):
        finished = time.time()
    return max(0, round(finished - started))


def start(args: dict[str, Any], **_kwargs: Any) -> str:
    """Start a detached Heretic run under the one-job lock."""
    try:
        with _jobs_lock():
            return _start_unlocked(args, **_kwargs)
    except Exception as error:
        return _dumps({"error": f"Could not start Heretic: {error}"})


def _start_unlocked(args: dict[str, Any], **_kwargs: Any) -> str:
    """Start a detached Heretic run and return the job id immediately."""
    job_dir: Path | None = None
    try:
        model = _validate_model(args.get("model"))
        n_trials = _validate_n_trials(
            100 if args.get("n_trials") is None else args.get("n_trials")
        )
        device = _validate_device(args.get("device") or "auto")
        quantization = _validate_quantization(args.get("quantization") or "none")
        if device == "cpu" and quantization == "bnb_4bit":
            raise ValueError("bnb_4bit needs a GPU; use quantization='none' with device='cpu'")

        active = _active_job()
        if active:
            return _dumps(
                {
                    "error": "Another Heretic job is already running.",
                    "job_id": active["job_id"],
                    "status": "running",
                    "log_tail": _tail(_job_dir(active["job_id"]) / "heretic.log", 2000),
                }
            )

        raw_commit = args.get("model_commit")
        if raw_commit in (None, ""):
            model_commit = None
        else:
            if not isinstance(raw_commit, str) or not re.fullmatch(
                r"[0-9a-fA-F]{40}", raw_commit
            ):
                raise ValueError("model_commit must be a 40-character git commit hash")
            model_commit = raw_commit.lower()

        binary = _heretic_command()
        save_directory = _resolve_save_directory(args.get("save_directory"), model)
        JOBS_ROOT.mkdir(parents=True, exist_ok=True)

        job_id = _new_job_id(model)
        job_dir = JOBS_ROOT / job_id
        job_dir.mkdir(parents=False, exist_ok=False)

        command = binary + [
            "--model",
            model,
            "--model-action",
            "save",
            "--save-directory",
            str(save_directory),
            "--export-strategy",
            "merge",
            "--trial-index",
            "0",
            "--checkpoint-action",
            "restart",
            "--n-trials",
            str(n_trials),
            "--quantization",
            quantization,
        ]
        if model_commit:
            command += ["--model-commit", model_commit]
        if device == "cpu":
            command.extend(["--device-map", "cpu", "--batch-size", "1"])
        job = {
            "job_id": job_id,
            "model": model,
            "model_commit": model_commit,
            "save_directory": str(save_directory),
            "n_trials": n_trials,
            "device": device,
            "quantization": quantization,
            "pid": None,
            "started_at": time.time(),
            "log_path": str(job_dir / "heretic.log"),
        }
        _write_json(job_dir / "command.json", {"command": command})
        _write_json(job_dir / "job.json", job)

        env = os.environ.copy()
        env.setdefault("PYTHONUNBUFFERED", "1")
        popen_kwargs: dict[str, Any] = {
            "cwd": str(job_dir),
            "stdin": subprocess.DEVNULL,
            "stdout": None,
            "stderr": subprocess.STDOUT,
            "env": env,
            "close_fds": True,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = (
                subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
            )
        else:
            popen_kwargs["start_new_session"] = True

        with (job_dir / "heretic.log").open("ab", buffering=0) as log:
            popen_kwargs["stdout"] = log
            process = subprocess.Popen(
                [sys.executable, str(Path(__file__).with_name("runner.py")), str(job_dir)],
                **popen_kwargs,
            )

        job["pid"] = process.pid
        with _CHILDREN_LOCK:
            _CHILDREN[process.pid] = process
        _write_json(job_dir / "job.json", job)
        return _dumps(
            {
                "job_id": job_id,
                "status": "running",
                "pid": process.pid,
                "model": model,
                "model_commit": model_commit,
                "save_directory": str(save_directory),
                "n_trials": n_trials,
                "device": device,
                "quantization": quantization,
                "log_path": str(job_dir / "heretic.log"),
                "message": (
                    "Heretic started in the background. Reply to the user now, then use "
                    "heretic_status to poll; do not wait for the run in one tool call."
                ),
            }
        )
    except Exception as error:
        if job_dir is not None and job_dir.is_dir():
            try:
                if not (job_dir / "result.json").exists():
                    _write_json(
                        job_dir / "result.json",
                        {
                            "exit_code": None,
                            "error": f"{type(error).__name__}: {error}",
                            "finished_at": time.time(),
                        },
                    )
            except OSError:
                pass
        return _dumps({"error": f"Could not start Heretic: {error}"})


def status(args: dict[str, Any], **_kwargs: Any) -> str:
    """Return the state and log tail of a Heretic job."""
    try:
        job = _select_job(args.get("job_id"))
        if job is None:
            return _dumps({"error": "No Heretic jobs found yet."})
        tail_lines = _validate_tail_lines(args.get("tail_lines") or 40)
        job_dir = _job_dir(job["job_id"])
        result = _read_json(job_dir / "result.json")
        if not isinstance(result, dict):
            result = {}
        state = _derive_status(job)
        if state in {"succeeded", "failed", "cancelled", "interrupted"}:
            _reap(int(job.get("pid") or 0))
        log_tail = _tail(job_dir / "heretic.log", LOG_TAIL_BYTES)
        lines = log_tail.splitlines()
        log_tail = "\n".join(lines[-tail_lines:])
        saved = _model_saved(job)
        payload: dict[str, Any] = {
            "job_id": job["job_id"],
            "status": state,
            "model": job.get("model"),
            "model_commit": job.get("model_commit"),
            "save_directory": job.get("save_directory"),
            "n_trials": job.get("n_trials"),
            "device": job.get("device"),
            "quantization": job.get("quantization"),
            "started_at": _iso(job.get("started_at")),
            "elapsed_seconds": _elapsed(job, result),
            "exit_code": result.get("exit_code"),
            "saved_model": saved,
            "saved_size_bytes": _saved_size(job) if saved else 0,
            "last_log_line": _last_line(log_tail),
            "log_tail": log_tail,
        }
        if result.get("error"):
            payload["error"] = result["error"]
        if state == "failed" and not saved:
            payload["hint"] = (
                "Check log_tail. Common causes: no compatible GPU/PyTorch, a gated model "
                "without HF_TOKEN, or not enough RAM/VRAM."
            )
        return _dumps(payload)
    except Exception as error:
        return _dumps({"error": f"Could not read Heretic job: {error}"})


def cancel(args: dict[str, Any], **_kwargs: Any) -> str:
    """Stop a running Heretic job and its process group."""
    try:
        job = _select_job(args.get("job_id"))
        if job is None:
            return _dumps({"error": "No Heretic jobs found yet."})
        state = _derive_status(job)
        if state != "running":
            return _dumps(
                {
                    "job_id": job["job_id"],
                    "status": state,
                    "message": "Job is not running; nothing to cancel.",
                }
            )

        pid = int(job.get("pid") or 0)
        if pid <= 0:
            raise ValueError("job has no pid")

        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True,
                timeout=20,
            )
        else:
            try:
                os.killpg(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            # Reap the leader if it already exited. Otherwise a zombie group leader can
            # make the group check look alive and delay cancellation by the full timeout.
            _reap(pid)
            deadline = time.time() + 8
            while time.time() < deadline and _group_alive(pid):
                time.sleep(0.2)
            if _group_alive(pid):
                try:
                    os.killpg(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                deadline = time.time() + 3
                while time.time() < deadline and _group_alive(pid):
                    time.sleep(0.1)

        _reap(pid)
        result_path = _job_dir(job["job_id"]) / "result.json"
        if not result_path.exists():
            _write_json(
                result_path,
                {
                    "cancelled": True,
                    "exit_code": None,
                    "finished_at": time.time(),
                },
            )
        return _dumps(
            {
                "job_id": job["job_id"],
                "status": "cancelled",
                "save_directory": job.get("save_directory"),
                "message": "Heretic was stopped. A partially saved model, if any, was left in place.",
            }
        )
    except Exception as error:
        return _dumps({"error": f"Could not cancel Heretic job: {error}"})
