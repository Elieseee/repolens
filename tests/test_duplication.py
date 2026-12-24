"""Tests for normalized duplicate code block detection."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from repolens.duplication import detect_duplicates
from repolens.models import FileMetrics


def _write_and_meta(root: Path, rel: str, text: str, lang: str = "Python") -> FileMetrics:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    lines = text.splitlines()
    return FileMetrics(rel, lang, len(lines), len(lines), 0, 0, len(text))


class DuplicationTests(unittest.TestCase):
    def test_detects_cross_file_duplicate_block_ignoring_whitespace(self) -> None:
        block = [
            "value = compute_total(items)",
            "tax = value * 0.2",
            "discount = calculate_discount(items)",
            "subtotal = value - discount",
            "final_amount = subtotal + tax",
            "record_invoice(final_amount)",
            "notify_customer(final_amount)",
            "audit_event('invoiced', final_amount)",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fa = _write_and_meta(root, "billing_a.py", "\n".join(block) + "\n")
            spaced = ["    " + line.replace("=", "  =  ") for line in block]
            fb = _write_and_meta(root, "billing_b.py", "\n".join(spaced) + "\n")
            report = detect_duplicates(root, [fa, fb], min_lines=6)
            self.assertEqual(len(report.blocks), 1)
            self.assertGreaterEqual(report.duplicated_lines, 6)
            self.assertGreater(report.duplication_pct, 0.0)
            self.assertIn("file_a", report.to_dict()["blocks"][0])

    def test_ignores_short_blocks_and_non_code_and_test_files(self) -> None:
        shared = "\n".join(f"line_entry_{i} = fetch_value({i})" for i in range(10)) + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fa = _write_and_meta(root, "doc_a.md", shared, lang="Markdown")
            fb = _write_and_meta(root, "doc_b.md", shared, lang="Markdown")
            ta = _write_and_meta(root, "tests/test_a.py", shared)
            tb = _write_and_meta(root, "tests/test_b.py", shared)
            report = detect_duplicates(root, [fa, fb, ta, tb], min_lines=6)
            self.assertEqual(report.blocks, ())
            self.assertEqual(report.duplication_pct, 0.0)

    def test_unique_files_report_zero_duplication(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fa = _write_and_meta(root, "a.py", "\n".join(f"alpha_{i} = {i} * 2" for i in range(12)))
            fb = _write_and_meta(root, "b.py", "\n".join(f"beta_{i} = {i} + 9" for i in range(12)))
            report = detect_duplicates(root, [fa, fb], min_lines=6)
            self.assertEqual(report.blocks, ())
            self.assertEqual(report.duplicated_lines, 0)


if __name__ == "__main__":
    unittest.main()
