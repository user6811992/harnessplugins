#!/usr/bin/env python3
"""Read-only MSI inspector for OpenCode and Hermes.

Windows: uses the built-in Windows Installer COM database API.
Linux/macOS: uses `msiinfo` from msitools for table listing and raw export.

It never modifies the MSI, never executes custom actions, and redacts values
whose column/property name looks like a key, serial, license, password, token,
or credential. Full structured analysis is available on Windows.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TABLE_RE = re.compile(r"^[A-Za-z0-9_]+$")


def _error(message: str) -> dict:
    return {"ok": False, "tool": "msi_inspect", "error": message}


def _validate(path: str, table: str | None, max_rows: int) -> tuple[Path, str | None, int]:
    target = Path(path).expanduser().resolve()
    if target.suffix.lower() != ".msi":
        raise ValueError("path must end in .msi")
    if not target.is_file():
        raise ValueError(f"file not found: {target}")
    if target.stat().st_size > 2 * 1024**3:
        raise ValueError("MSI is larger than 2 GiB")
    if table is not None and not TABLE_RE.match(table):
        raise ValueError("table must contain only letters, digits, and underscores")
    max_rows = max(1, min(int(max_rows), 1000))
    return target, table, max_rows


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _run(command: list[str], timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=timeout,
    )


def _windows(path: Path, table: str | None, max_rows: int) -> dict:
    script = Path(__file__).with_name("msi_inspect.ps1")
    if not script.is_file():
        raise RuntimeError(f"missing PowerShell helper: {script}")
    powershell = shutil.which("powershell") or r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
    with tempfile.NamedTemporaryFile(delete=False, suffix=".json") as handle:
        out_file = handle.name
    try:
        command = [
            powershell,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            "-Path",
            str(path),
            "-MaxRows",
            str(max_rows),
            "-OutFile",
            out_file,
        ]
        if table:
            command += ["-Table", table]
        result = _run(command)
        raw = ""
        if os.path.exists(out_file):
            raw = Path(out_file).read_text(encoding="utf-8-sig")
        if not raw.strip():
            raw = result.stdout.strip()
        if not raw:
            detail = (result.stderr or "").strip()[-1000:]
            raise RuntimeError(f"PowerShell returned no JSON: {detail}")
        return json.loads(raw)
    finally:
        try:
            os.unlink(out_file)
        except OSError:
            pass


def _linux(path: Path, table: str | None, max_rows: int) -> dict:
    msiinfo = shutil.which("msiinfo")
    if not msiinfo:
        raise RuntimeError(
            "msiinfo not found. Install msitools (for example: sudo apt install msitools) "
            "or run this tool on Windows."
        )

    tables_result = _run([msiinfo, "tables", str(path)])
    if tables_result.returncode != 0:
        raise RuntimeError(tables_result.stderr.strip() or "msiinfo tables failed")
    tables = [line.strip() for line in tables_result.stdout.splitlines() if line.strip()]

    payload = {
        "ok": True,
        "tool": "msi_inspect",
        "platform": "msiinfo",
        "path": str(path),
        "size": path.stat().st_size,
        "sha256": _sha256(path),
        "tables": tables,
        "errors": [],
        "redacted": False,
    }

    if table:
        if table not in tables:
            raise RuntimeError(f"table not found: {table}")
        export = _run([msiinfo, "export", str(path), table])
        if export.returncode != 0:
            raise RuntimeError(export.stderr.strip() or "msiinfo export failed")
        lines = export.stdout.splitlines()
        payload["selected_table"] = table
        payload["rows"] = lines[:max_rows]
        payload["truncated"] = len(lines) > max_rows
        return payload

    summary = _run([msiinfo, "suminfo", str(path)])
    payload["summary_raw"] = summary.stdout.strip().splitlines() if summary.returncode == 0 else []
    if summary.returncode != 0:
        payload["errors"].append(summary.stderr.strip())
    return payload


def inspect(path: str, table: str | None = None, max_rows: int = 200) -> dict:
    target, table, max_rows = _validate(path, table, max_rows)
    if os.name == "nt":
        return _windows(target, table, max_rows)
    return _linux(target, table, max_rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only MSI inspector")
    parser.add_argument("path", help="path to the .msi file")
    parser.add_argument("--table", help="dump one MSI table")
    parser.add_argument("--max-rows", type=int, default=200, help="row limit per table (default 200)")
    parser.add_argument("--out", help="also write JSON to this file")
    parser.add_argument("--pretty", action="store_true", help="pretty-print JSON")
    args = parser.parse_args()

    try:
        payload = inspect(args.path, args.table, args.max_rows)
    except Exception as error:
        payload = _error(f"{type(error).__name__}: {error}")
        print(json.dumps(payload, ensure_ascii=False))
        raise SystemExit(1)

    text = json.dumps(payload, ensure_ascii=False, indent=2 if args.pretty else None)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
