"""Tests for standalone interactive HTML dashboard generation."""

from __future__ import annotations

import unittest

from repolens.html_report import format_html
from repolens.models import (
    FunctionMetric,
    HealthCheck,
    HealthReport,
    LanguageSummary,
    ScanResult,
    SecurityFinding,
)


class HtmlReportTests(unittest.TestCase):
    def _sample_result(self) -> ScanResult:
        return ScanResult(
            root="/workspace/demo",
            total_files=4,
            total_lines=120,
            total_code_lines=95,
            total_comment_lines=10,
            total_blank_lines=15,
            languages=(LanguageSummary("Python", 4, 95, 10, 15, 100.0),),
            files=(),
            hotspots=(FunctionMetric("<script>xss</script>", "src/a.py", 5, 20, 16, 6, 1, 1),),
            security_findings=(
                SecurityFinding(
                    "SEC001",
                    "AWS Key",
                    "CRITICAL",
                    "cfg.py",
                    2,
                    "AKIA***DEF",
                    "Rotate key.",
                ),
            ),
            dependencies=(),
            health=HealthReport(
                score=92,
                grade="A",
                checks=(HealthCheck("Documentation", "README.md", True, 15.0, 15.0, "OK"),),
                recommendations=(),
            ),
            tree="|-- src",
        )

    def test_html_report_structure_and_xss_escaping(self) -> None:
        html_doc = format_html(self._sample_result())
        self.assertTrue(html_doc.startswith("<!doctype html>"))
        self.assertIn("REPOLENS v2.0.0", html_doc)
        self.assertIn("hotspot-filter", html_doc)
        self.assertIn("sortable", html_doc)
        self.assertIn("Architecture Coupling", html_doc)
        self.assertIn("Code Duplication", html_doc)
        self.assertIn("sev-filter", html_doc)
        self.assertIn("copy-mermaid", html_doc)
        self.assertNotIn("<script>xss</script>", html_doc)
        self.assertIn("&lt;script&gt;xss&lt;/script&gt;", html_doc)
        self.assertNotIn("http://", html_doc)
        self.assertNotIn("https://", html_doc)


if __name__ == "__main__":
    unittest.main()
