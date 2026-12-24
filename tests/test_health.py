"""Tests for the 100-point repository engineering health scoring engine."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from repolens.health import evaluate_health
from repolens.models import FileMetrics, FunctionMetric, SecurityFinding


class HealthTests(unittest.TestCase):
    def _make_file(self, path: str, code_lines: int = 40) -> FileMetrics:
        return FileMetrics(
            path=path,
            language="Python",
            total_lines=code_lines,
            code_lines=code_lines,
            comment_lines=0,
            blank_lines=0,
            size_bytes=code_lines * 20,
        )

    def test_perfect_repository_scores_a_plus(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "# Project\n" + "Detailed docs. " * 40, encoding="utf-8"
            )
            files = [
                self._make_file("README.md", 20),
                self._make_file("LICENSE", 20),
                self._make_file(".gitignore", 5),
                self._make_file("pyproject.toml", 20),
                self._make_file(".github/workflows/ci.yml", 25),
                self._make_file("src/app.py", 100),
                self._make_file("tests/test_app.py", 50),
            ]
            clean_fn = FunctionMetric("run", "src/app.py", 1, 10, 10, 3, 1, 1)
            report = evaluate_health(root, files, [clean_fn], [])
            self.assertEqual(report.score, 100)
            self.assertEqual(report.grade, "A+")
            self.assertEqual(report.recommendations, ())

    def test_bare_repository_scores_low_with_recommendations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = [self._make_file("script.py", 80)]
            critical = SecurityFinding(
                "SEC001", "AWS Access Key ID", "CRITICAL", "script.py", 1, "AKIA***DEF", "Rotate"
            )
            report = evaluate_health(root, files, [], [critical])
            self.assertLess(report.score, 50)
            self.assertEqual(report.grade, "F")
            self.assertGreaterEqual(len(report.recommendations), 4)

    def test_short_readme_gets_partial_credit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("# Hi\n", encoding="utf-8")
            report = evaluate_health(root, [self._make_file("README.md", 1)], [], [])
            doc_check = next(c for c in report.checks if c.category == "Documentation")
            self.assertEqual(doc_check.score, 8.0)


if __name__ == "__main__":
    unittest.main()
