"""Tests for terminal, JSON, Markdown, SARIF 2.1.0, and badge formatters."""

from __future__ import annotations

import json
import unittest

from repolens.formatters import (
    format_badge,
    format_json,
    format_markdown,
    format_sarif,
    format_terminal,
)
from repolens.models import (
    FunctionMetric,
    HealthCheck,
    HealthReport,
    LanguageSummary,
    ScanResult,
    SecurityFinding,
)


class FormatterTests(unittest.TestCase):
    def _sample_result(self) -> ScanResult:
        return ScanResult(
            root="/workspace/demo",
            total_files=5,
            total_lines=200,
            total_code_lines=150,
            total_comment_lines=20,
            total_blank_lines=30,
            languages=(LanguageSummary("Python", 5, 150, 20, 30, 100.0),),
            files=(),
            hotspots=(FunctionMetric("run", "src/main.py", 10, 30, 21, 7, 2, 1),),
            security_findings=(
                SecurityFinding(
                    "SEC101",
                    "Dynamic Code Execution",
                    "HIGH",
                    "src/main.py",
                    15,
                    "run_dynamic()",
                    "Avoid dynamic execution.",
                ),
            ),
            dependencies=(),
            health=HealthReport(
                score=88,
                grade="A-",
                checks=(HealthCheck("Documentation", "README.md", True, 15.0, 15.0, "Present"),),
                recommendations=("Resolve 1 security finding(s).",),
            ),
            tree="|-- src",
        )

    def test_terminal_no_color_has_no_ansi_escape(self) -> None:
        output = format_terminal(self._sample_result(), color=False)
        self.assertNotIn("\033[", output)
        self.assertIn("88/100", output)
        self.assertIn("SEC101", output)

    def test_json_output_is_valid(self) -> None:
        parsed = json.loads(format_json(self._sample_result()))
        self.assertEqual(parsed["health"]["score"], 88)
        self.assertEqual(parsed["total_files"], 5)

    def test_markdown_output_contains_tables(self) -> None:
        md = format_markdown(self._sample_result())
        self.assertIn("# RepoLens Audit Report", md)
        self.assertIn("| Status | Category |", md)
        self.assertIn("SEC101", md)

    def test_sarif_output_is_valid_2_1_0(self) -> None:
        sarif = json.loads(format_sarif(self._sample_result()))
        self.assertEqual(sarif["version"], "2.1.0")
        run = sarif["runs"][0]
        self.assertEqual(run["tool"]["driver"]["name"], "RepoLens")
        self.assertEqual(run["results"][0]["level"], "error")
        self.assertEqual(run["results"][0]["ruleId"], "SEC101")

    def test_badge_reflects_score_and_color(self) -> None:
        badge = format_badge(self._sample_result())
        self.assertIn("img.shields.io/badge/repolens-", badge)
        self.assertIn("green", badge)


if __name__ == "__main__":
    unittest.main()
