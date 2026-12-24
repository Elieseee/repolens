"""Tests for baseline snapshot creation and regression gating."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from repolens.baseline import (
    compare_with_baseline,
    create_baseline,
    load_baseline,
    save_baseline,
)
from repolens.cli import main
from repolens.models import (
    FunctionMetric,
    HealthReport,
    ScanResult,
    SecurityFinding,
)


def _scan(
    score: int,
    findings: tuple[SecurityFinding, ...] = (),
    hotspots: tuple[FunctionMetric, ...] = (),
) -> ScanResult:
    return ScanResult(
        root="/tmp/demo",
        total_files=2,
        total_lines=50,
        total_code_lines=40,
        total_comment_lines=5,
        total_blank_lines=5,
        languages=(),
        files=(),
        hotspots=hotspots,
        security_findings=findings,
        dependencies=(),
        health=HealthReport(score=score, grade="A", checks=(), recommendations=()),
        tree=".",
    )


class BaselineTests(unittest.TestCase):
    def test_save_load_and_detect_no_regression(self) -> None:
        base_scan = _scan(95)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "baseline.json"
            save_baseline(base_scan, path)
            loaded = load_baseline(path)
            diff = compare_with_baseline(_scan(97), loaded)
            self.assertEqual(diff.score_delta, 2)
            self.assertFalse(diff.has_regressions)

    def test_detects_new_finding_and_new_hotspot_regression(self) -> None:
        old_finding = SecurityFinding("SEC101", "Eval", "HIGH", "a.py", 1, "old", "fix")
        new_finding = SecurityFinding("SEC105", "SQL", "HIGH", "b.py", 4, "new", "fix")
        old_fn = FunctionMetric("f", "a.py", 1, 20, 20, 16, 2, 1)
        worse_fn = FunctionMetric("f", "a.py", 1, 25, 25, 20, 3, 1)

        baseline = create_baseline(_scan(92, findings=(old_finding,), hotspots=(old_fn,)))
        current = _scan(85, findings=(new_finding,), hotspots=(worse_fn,))
        diff = compare_with_baseline(current, baseline)
        self.assertTrue(diff.has_regressions)
        self.assertEqual(len(diff.new_findings), 1)
        self.assertEqual(diff.resolved_findings, 1)
        self.assertEqual(len(diff.new_hotspots), 1)
        self.assertEqual(diff.to_dict()["has_regressions"], True)

    def test_cli_baseline_and_no_regression_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
            base_file = root / ".repolens-baseline.json"

            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(main(["baseline", str(root), "-o", str(base_file)]), 0)
            self.assertTrue(base_file.is_file())

            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(
                    [
                        "scan",
                        str(root),
                        "--baseline",
                        str(base_file),
                        "--no-regression",
                        "--no-color",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertIn("PASS (no regressions)", buf.getvalue())

            # Introduce a security finding -> regression gate must exit 1
            fake_key = "AKIA" + "0123456789ABCDEF"
            (root / "leak.py").write_text(f'k = "{fake_key}"\n', encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                code_fail = main(
                    [
                        "scan",
                        str(root),
                        "--baseline",
                        str(base_file),
                        "--no-regression",
                        "--no-color",
                    ]
                )
            self.assertEqual(code_fail, 1)
            self.assertIn("REGRESSION DETECTED", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
