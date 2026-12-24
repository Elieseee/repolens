"""Tests for Git diff-scoped auditing."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from repolens.diff import get_changed_files, scan_diff


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )


class DiffTests(unittest.TestCase):
    def _init_repo(self, root: Path) -> None:
        _git(root, "init", "-b", "main")
        _git(root, "config", "user.name", "Test")
        _git(root, "config", "user.email", "test@example.com")
        (root / "clean.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
        _git(root, "add", "clean.py")
        _git(root, "commit", "-m", "initial")

    def test_scan_diff_limits_scope_to_changed_and_untracked_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._init_repo(root)
            (root / "new_feature.py").write_text(
                "def feat(x):\n    return x * 2\n", encoding="utf-8"
            )
            changed = get_changed_files(root)
            self.assertEqual(changed, ["new_feature.py"])

            result = scan_diff(root)
            paths = {f.path for f in result.files}
            self.assertEqual(paths, {"new_feature.py"})

    def test_scan_diff_detects_staged_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._init_repo(root)
            (root / "staged.py").write_text("def s():\n    return 2\n", encoding="utf-8")
            _git(root, "add", "staged.py")
            changed = get_changed_files(root, staged=True)
            self.assertEqual(changed, ["staged.py"])

    def test_get_changed_files_outside_git_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError):
                get_changed_files(Path(tmp))


if __name__ == "__main__":
    unittest.main()
