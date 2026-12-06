import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tools  # noqa: E402


class ToolTest(unittest.TestCase):
    def test_rejects_non_msi(self) -> None:
        result = json.loads(tools.msi_inspect({"path": "C:/not-an-msi.txt"}))
        self.assertFalse(result["ok"])

    def test_missing_cli(self) -> None:
        with mock.patch.object(tools, "_cli_path", side_effect=FileNotFoundError("missing")):
            result = json.loads(tools.msi_inspect({"path": "C:/x.msi"}))
        self.assertFalse(result["ok"])
        self.assertIn("missing", result["error"])

    def test_fake_cli(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            fake = Path(directory) / "fake.py"
            fake.write_text(
                "import json\nprint(json.dumps({'ok': True, 'summary': {'ProductName': 'X'}}))\n",
                encoding="utf-8",
            )
            with mock.patch.object(tools, "_cli_path", return_value=fake):
                result = json.loads(tools.msi_inspect({"path": "C:/x.msi", "max_rows": 3}))
        self.assertTrue(result["ok"])
        self.assertEqual(result["summary"]["ProductName"], "X")


if __name__ == "__main__":
    unittest.main()
