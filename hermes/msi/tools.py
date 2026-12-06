"""Hermes tool: read-only MSI inspection."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

CLI_NAME = "msi_inspect.py"


def _cli_path() -> Path:
    configured = os.environ.get("MSI_INSPECT_CLI")
    candidates = []
    if configured:
        candidates.append(Path(configured).expanduser())
    candidates += [
        Path(__file__).resolve().parents[2] / "shared" / "msi" / CLI_NAME,
        Path.home() / ".local" / "share" / "msi-inspect" / CLI_NAME,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise FileNotFoundError(
        "MSI inspector not found. Set MSI_INSPECT_CLI to the path of "
        f"{CLI_NAME} (for example ~/harnessplugins/shared/msi/{CLI_NAME})."
    )


def _dumps(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False)


def msi_inspect(args: dict[str, Any], **_kwargs: Any) -> str:
    try:
        path = str(args.get("path") or "").strip()
        if not path:
            raise ValueError("path is required")
        if not path.lower().endswith(".msi"):
            raise ValueError("path must end in .msi")
        table = args.get("table")
        if table is not None:
            table = str(table).strip()
            if not table:
                table = None
        max_rows = int(args.get("max_rows") or 200)
        if not 1 <= max_rows <= 1000:
            raise ValueError("max_rows must be between 1 and 1000")

        cli = _cli_path()
        command = [sys.executable, str(cli), path, "--max-rows", str(max_rows)]
        if table:
            command += ["--table", table]
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        raw = (result.stdout or "").strip()
        if not raw:
            detail = (result.stderr or "").strip()[-800:]
            return _dumps({"ok": False, "error": f"inspector returned no output: {detail}"})
        try:
            payload = json.loads(raw)
        except ValueError:
            detail = raw[-800:]
            return _dumps({"ok": False, "error": f"inspector returned invalid JSON: {detail}"})
        return _dumps(payload)
    except Exception as error:
        return _dumps({"ok": False, "error": f"{type(error).__name__}: {error}"})
