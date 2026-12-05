"""Run one Heretic command in the background and record its exit code."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path


def _append(job_dir: Path, text: str) -> None:
    try:
        with (job_dir / "heretic.log").open("ab", buffering=0) as handle:
            handle.write(text.encode("utf-8", "replace"))
    except OSError:
        pass


def _write_result(job_dir: Path, rc: int | None, error: str | None, duration: float) -> None:
    result_path = job_dir / "result.json"
    if result_path.exists():
        # A cancel already recorded the outcome; do not overwrite it.
        return
    payload = {
        "exit_code": rc,
        "finished_at": time.time(),
        "duration_seconds": round(duration, 1),
    }
    if error:
        payload["error"] = error
    tmp = result_path.with_name("result.json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, result_path)


def main() -> int:
    if len(sys.argv) != 2:
        return 2
    job_dir = Path(sys.argv[1])
    try:
        command = json.loads((job_dir / "command.json").read_text(encoding="utf-8"))["command"]
        if not isinstance(command, list) or not command:
            raise ValueError("empty command")
    except Exception as error:
        message = f"{type(error).__name__}: {error}"
        _append(job_dir, f"\n[runner] cannot read command.json: {message}\n")
        _write_result(job_dir, None, message, 0.0)
        return 2

    # Windows needs the headless wrapper because questionary builds a console
    # object eagerly, even when every answer is already in settings.
    if os.name == "nt" and os.environ.get("HERETIC_PYTHON"):
        command = [
            os.environ["HERETIC_PYTHON"],
            str(Path(__file__).with_name("heretic_headless.py")),
            *command[1:],
        ]

    started = time.time()
    _append(job_dir, f"\n[runner] {time.strftime('%Y-%m-%d %H:%M:%S')} starting Heretic\n")
    rc: int | None = None
    error: str | None = None
    try:
        with (job_dir / "heretic.log").open("ab", buffering=0) as log:
            rc = subprocess.run(
                command,
                cwd=str(job_dir),
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                env=os.environ.copy(),
            ).returncode
    except BaseException as exc:
        error = f"{type(exc).__name__}: {exc}"
        _append(job_dir, f"\n[runner] failed: {error}\n")

    _write_result(job_dir, rc, error, time.time() - started)
    return 0 if rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
