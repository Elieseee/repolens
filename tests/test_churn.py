"""Tests for Git churn x complexity risk analysis."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from repolens.churn import analyze_churn_risk
from repolens.models import FileMetrics, FunctionMetric


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=True,
        capture_output=True,
        text=True,
    )


class ChurnRiskTests(unittest.TestCase):
    def test_non_git_directory_returns_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = analyze_churn_risk(Path(tmp), [])
            self.assertFalse(report.git_available)
            self.assertEqual(report.files, ())

    def test_ranks_hot_complex_file_highest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _git(root, "init")
            _git(root, "config", "user.email", "test@example.com")
            _git(root, "config", "user.name", "Tester")

            (root / "stable.py").write_text("x = 1\n", encoding="utf-8")
            (root / "hot.py").write_text("y = 1\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "init")

            for i in range(3):
                (root / "hot.py").write_text(f"y = {i + 2}\n", encoding="utf-8")
                _git(root, "add", "hot.py")
                _git(root, "commit", "-m", f"update {i}")

            files = [
                FileMetrics(
                    "hot.py",
                    "Python",
                    20,
                    18,
                    1,
                    1,
                    200,
                    functions=(FunctionMetric("run", "hot.py", 1, 20, 20, 12, 3, 1),),
                ),
                FileMetrics(
                    "stable.py",
                    "Python",
                    5,
                    4,
                    0,
                    1,
                    50,
                    functions=(FunctionMetric("ok", "stable.py", 1, 5, 5, 1, 0, 0),),
                ),
            ]
            report = analyze_churn_risk(root, files, days=30)
            self.assertTrue(report.git_available)
            self.assertEqual(len(report.files), 2)
            self.assertEqual(report.files[0].path, "hot.py")
            self.assertGreater(report.files[0].risk_score, report.files[1].risk_score)
            self.assertEqual(report.files[0].commits, 4)


if __name__ == "__main__":
    unittest.main()
