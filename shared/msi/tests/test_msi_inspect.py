import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import msi_inspect  # noqa: E402


class ValidationTest(unittest.TestCase):
    def test_rejects_non_msi(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".txt") as handle:
            with self.assertRaises(ValueError):
                msi_inspect._validate(handle.name, None, 200)

    def test_rejects_bad_table(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".msi") as handle:
            with self.assertRaises(ValueError):
                msi_inspect._validate(handle.name, "Property; DROP", 200)

    def test_clamps_rows(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".msi") as handle:
            _, _, rows = msi_inspect._validate(handle.name, None, 5000)
            self.assertEqual(rows, 1000)

    def test_error_shape(self) -> None:
        payload = msi_inspect._error("boom")
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["tool"], "msi_inspect")


if __name__ == "__main__":
    unittest.main()
