"""Integration tests for the interactive CLI and --demo entry point."""

from __future__ import annotations

import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from inventory import Manager
from main import InventoryCLI, main


class TestInventoryCLI(unittest.TestCase):
    """Verify CLI menu flows, demo mode, and persistence integration."""

    def test_demo_flag_runs_cleanly(self) -> None:
        buf = io.StringIO()
        with patch("sys.stdout", new=buf):
            code = main(["--demo"])
        output = buf.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("PYTHON OOP ARCHITECTURE SHOWCASE", output)
        self.assertIn("ENTERPRISE SMART INVENTORY & ASSET AUDIT REPORT", output)

    def test_interactive_add_checkout_return_save_and_exit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            save_file = Path(tmp_dir) / "cli_inventory.json"
            cli = InventoryCLI(Manager("CLI Test Org"), save_path=save_file)

            # Sequence:
            # 4 -> register Book BK-500
            # 5 -> checkout BK-500 on 2026-11-01 to "Sam"
            # 6 -> return BK-500 on 2026-11-20 (19 days -> 5 overdue days * $1.50 = $7.50)
            # 1 -> view audit report
            # 0 -> exit and confirm save ("y")
            inputs = iter(
                [
                    "4", "1", "BK-500", "Clean Refactoring", "55.0", "CLI Test", "Martin", "300", "ISBN-500", "Engineering",
                    "5", "BK-500", "Sam", "2026-11-01",
                    "6", "BK-500", "2026-11-20",
                    "1",
                    "0", "y",
                ]
            )
            buf = io.StringIO()
            with patch("builtins.input", side_effect=lambda _: next(inputs)):
                with patch("sys.stdout", new=buf):
                    cli.run()

            output = buf.getvalue()
            self.assertIn("[OK] Added:", output)
            self.assertIn("Total fee charged: $7.50", output)
            self.assertIn("Clean Refactoring", output)
            self.assertTrue(save_file.exists())

            reloaded = Manager.load_from_json(save_file)
            self.assertIn("BK-500", reloaded)
            self.assertEqual(reloaded.calculate_collected_fees(), 7.50)

    def test_corrupt_file_returns_error_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            bad_file = Path(tmp_dir) / "bad.json"
            bad_file.write_text("{not valid json", encoding="utf-8")
            err = io.StringIO()
            with patch("sys.stderr", new=err):
                code = main(["--file", str(bad_file)])
            self.assertEqual(code, 1)
            self.assertIn("[ERROR]", err.getvalue())


if __name__ == "__main__":
    unittest.main()
