"""Lifecycle tests with a fake Heretic executable (no GPU or model needed)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

PLUGIN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_DIR))

import tools  # noqa: E402

FAKE_HERETIC = r'''
import os, sys, time
from pathlib import Path

args = sys.argv[1:]
save = Path(args[args.index("--save-directory") + 1])
delay = float(os.environ.get("FAKE_HERETIC_DELAY", "0"))
print("fake heretic starting", flush=True)
if delay:
    time.sleep(delay)
save.mkdir(parents=True, exist_ok=True)
(save / "config.json").write_text("{}", encoding="utf-8")
(save / "model.safetensors").write_text("weights", encoding="utf-8")
print("fake heretic done", flush=True)
'''


class JobLifecycleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.fake = self.root / "fake_heretic.py"
        self.fake.write_text(FAKE_HERETIC, encoding="utf-8")

        self.old_jobs_root = tools.JOBS_ROOT
        tools.JOBS_ROOT = self.root / "jobs"
        self.addCleanup(setattr, tools, "JOBS_ROOT", self.old_jobs_root)

        patcher = mock.patch.object(
            tools, "_heretic_command", return_value=[sys.executable, str(self.fake)]
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def wait_for(self, job_id: str, timeout: float = 15) -> dict:
        deadline = time.time() + timeout
        last = {}
        while time.time() < deadline:
            last = json.loads(tools.status({"job_id": job_id, "tail_lines": 10}))
            if last.get("status") in {"succeeded", "failed", "cancelled", "interrupted"}:
                return last
            time.sleep(0.1)
        self.fail(f"job did not finish: {last}")

    def test_start_status_and_save(self) -> None:
        save_directory = self.root / "out"
        response = json.loads(
            tools.start(
                {
                    "model": "fake/model",
                    "save_directory": str(save_directory),
                    "n_trials": 1,
                    "batch_size": 16,
                    "device": "cpu",
                    "quantization": "none",
                }
            )
        )
        self.assertIn("job_id", response, response)
        command = json.loads(
            (tools.JOBS_ROOT / response["job_id"] / "command.json").read_text(encoding="utf-8")
        )["command"]
        for flag in ("--model-action", "--save-directory", "--export-strategy", "--trial-index"):
            self.assertIn(flag, command)
        self.assertIn("merge", command)
        self.assertIn("save", command)
        self.assertIn("--device-map", command)
        self.assertIn("cpu", command)
        self.assertIn("--batch-size", command)
        self.assertIn("16", command)

        result = self.wait_for(response["job_id"])
        self.assertEqual(result["status"], "succeeded", result)
        self.assertEqual(result["device"], "cpu")
        self.assertEqual(result["batch_size"], 16)
        self.assertTrue(result["saved_model"], result)
        self.assertGreater(result["saved_size_bytes"], 0)
        self.assertTrue((save_directory / "config.json").is_file())

    def test_cancel_running_job(self) -> None:
        with mock.patch.dict(os.environ, {"FAKE_HERETIC_DELAY": "30"}):
            response = json.loads(
                tools.start(
                    {
                        "model": "fake/model",
                        "save_directory": str(self.root / "cancelled"),
                        "n_trials": 1,
                    }
                )
            )
            self.assertIn("job_id", response, response)
            job_id = response["job_id"]
            time.sleep(0.5)

            running = json.loads(tools.status({"job_id": job_id}))
            self.assertEqual(running["status"], "running", running)

            cancelled = json.loads(tools.cancel({"job_id": job_id}))
            self.assertEqual(cancelled["status"], "cancelled", cancelled)

            final = json.loads(tools.status({"job_id": job_id}))
            self.assertEqual(final["status"], "cancelled", final)

    def test_rejects_path_traversal_job_id(self) -> None:
        result = json.loads(tools.status({"job_id": "../outside"}))
        self.assertIn("error", result)

    def test_cpu_rejects_bnb_4bit(self) -> None:
        result = json.loads(
            tools.start(
                {
                    "model": "fake/model",
                    "device": "cpu",
                    "quantization": "bnb_4bit",
                }
            )
        )
        self.assertIn("error", result)
        self.assertIn("GPU", result["error"])

    def test_missing_heretic_returns_error(self) -> None:
        with mock.patch.object(
            tools, "_heretic_command", side_effect=ValueError("Heretic executable not found")
        ):
            result = json.loads(tools.start({"model": "fake/model"}))
        self.assertIn("error", result)
        self.assertFalse(tools.JOBS_ROOT.exists())

    def test_refuses_non_empty_save_directory(self) -> None:
        save_directory = self.root / "occupied"
        save_directory.mkdir()
        (save_directory / "keep.txt").write_text("keep", encoding="utf-8")

        result = json.loads(
            tools.start({"model": "fake/model", "save_directory": str(save_directory)})
        )
        self.assertIn("error", result)
        self.assertIn("not empty", result["error"])


if __name__ == "__main__":
    unittest.main()
