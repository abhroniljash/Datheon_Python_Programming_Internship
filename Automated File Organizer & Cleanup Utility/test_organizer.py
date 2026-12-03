"""Unit tests for organizer.py."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import organizer


class TestOrganizer(unittest.TestCase):
    """Covers categorization, collisions, error handling, recursion, and CLI."""

    def test_top_level_categorization_and_case_insensitivity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "resume.pdf").write_text("pdf", encoding="utf-8")
            (root / "photo.JPG").write_text("jpg", encoding="utf-8")
            (root / "clip.mp4").write_text("mp4", encoding="utf-8")
            (root / "backup.zip").write_text("zip", encoding="utf-8")
            (root / "app.py").write_text("print('hi')", encoding="utf-8")
            (root / "notes.unknown").write_text("raw", encoding="utf-8")

            summary = organizer.organize_directory(root)

            self.assertEqual(summary.total_scanned, 6)
            self.assertEqual(summary.total_relocated, 5)
            self.assertEqual(summary.skipped, 1)
            self.assertEqual(summary.errors, 0)
            self.assertTrue((root / "Documents" / "resume.pdf").exists())
            self.assertTrue((root / "Images" / "photo.JPG").exists())
            self.assertTrue((root / "Videos" / "clip.mp4").exists())
            self.assertTrue((root / "Archives" / "backup.zip").exists())
            self.assertTrue((root / "Code" / "app.py").exists())
            self.assertTrue((root / "notes.unknown").exists())
            self.assertFalse((root / "Others").exists())

    def test_include_others_moves_unrecognized_extensions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data.custom").write_text("custom", encoding="utf-8")

            summary = organizer.organize_directory(root, include_others=True)

            self.assertEqual(summary.total_relocated, 1)
            self.assertTrue((root / "Others" / "data.custom").exists())

    def test_naming_collision_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "Documents"
            docs.mkdir()
            (docs / "report.pdf").write_text("existing", encoding="utf-8")
            (docs / "report (1).pdf").write_text("existing-1", encoding="utf-8")
            (root / "report.pdf").write_text("incoming", encoding="utf-8")

            summary = organizer.organize_directory(root)

            self.assertEqual(summary.total_relocated, 1)
            self.assertEqual(summary.collisions_resolved, 1)
            self.assertEqual((docs / "report.pdf").read_text(encoding="utf-8"), "existing")
            self.assertEqual((docs / "report (1).pdf").read_text(encoding="utf-8"), "existing-1")
            self.assertEqual((docs / "report (2).pdf").read_text(encoding="utf-8"), "incoming")

    def test_file_exists_error_retry_on_move(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "photo.png"
            src.write_text("img", encoding="utf-8")

            real_move = organizer.shutil.move
            call_count = {"n": 0}

            def flaky_move(src_arg: str, dst_arg: str) -> str:
                call_count["n"] += 1
                if call_count["n"] == 1:
                    raise FileExistsError("simulated race condition")
                return real_move(src_arg, dst_arg)

            with mock.patch("organizer.shutil.move", side_effect=flaky_move):
                summary = organizer.organize_directory(root)

            self.assertEqual(summary.total_relocated, 1)
            self.assertEqual(summary.collisions_resolved, 1)
            self.assertEqual(summary.errors, 0)
            self.assertTrue((root / "Images" / "photo (1).png").exists())

    def test_permission_error_is_handled_gracefully(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "locked.pdf").write_text("secret", encoding="utf-8")
            (root / "ok.png").write_text("image", encoding="utf-8")

            real_move = organizer.shutil.move

            def selective_permission_error(src_arg: str, dst_arg: str) -> str:
                if Path(src_arg).name == "locked.pdf":
                    raise PermissionError("file is locked")
                return real_move(src_arg, dst_arg)

            with mock.patch("organizer.shutil.move", side_effect=selective_permission_error):
                summary = organizer.organize_directory(root)

            self.assertEqual(summary.total_relocated, 1)
            self.assertEqual(summary.errors, 1)
            self.assertTrue((root / "locked.pdf").exists())
            self.assertTrue((root / "Images" / "ok.png").exists())

    def test_recursive_tree_and_empty_dir_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nested = root / "incoming" / "batch1"
            nested.mkdir(parents=True)
            (nested / "notes.txt").write_text("hello", encoding="utf-8")
            (root / "incoming" / "script.py").write_text("x = 1", encoding="utf-8")
            # Pre-existing category folder should not be walked or deleted
            (root / "Documents").mkdir()
            (root / "Documents" / "existing.pdf").write_text("keep", encoding="utf-8")

            summary = organizer.organize_directory(root, recursive=True, cleanup_empty=True)

            self.assertEqual(summary.total_relocated, 2)
            self.assertEqual(summary.empty_dirs_removed, 2)
            self.assertTrue((root / "Documents" / "notes.txt").exists())
            self.assertTrue((root / "Documents" / "existing.pdf").exists())
            self.assertTrue((root / "Code" / "script.py").exists())
            self.assertFalse((root / "incoming").exists())

    def test_dry_run_does_not_modify_filesystem(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a").mkdir()
            (root / "b").mkdir()
            (root / "a" / "doc.pdf").write_text("1", encoding="utf-8")
            (root / "b" / "doc.pdf").write_text("2", encoding="utf-8")

            summary = organizer.organize_directory(root, recursive=True, dry_run=True)

            self.assertEqual(summary.total_relocated, 2)
            self.assertEqual(summary.collisions_resolved, 1)
            self.assertFalse((root / "Documents").exists())
            self.assertTrue((root / "a" / "doc.pdf").exists())
            self.assertTrue((root / "b" / "doc.pdf").exists())

    def test_cli_exit_codes_and_log_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "archive.zip").write_text("zip", encoding="utf-8")
            log_path = root / "run.log"

            exit_code = organizer.main([str(root), "--log-file", str(log_path)])
            self.assertEqual(exit_code, 0)
            self.assertTrue((root / "Archives" / "archive.zip").exists())
            self.assertTrue(log_path.exists())
            self.assertIn("Moved 'archive.zip'", log_path.read_text(encoding="utf-8"))

            missing_code = organizer.main([str(root / "nonexistent")])
            self.assertEqual(missing_code, 1)


if __name__ == "__main__":
    unittest.main()
