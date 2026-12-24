"""End-to-end tests for the RepoLens CLI entrypoint."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from repolens.cli import VERSION, main


class CliTests(unittest.TestCase):
    def _create_sample_repo(self, root: Path) -> None:
        (root / "README.md").write_text("# Sample\n" + "docs " * 100, encoding="utf-8")
        (root / "LICENSE").write_text("MIT\n", encoding="utf-8")
        (root / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
        (root / "pyproject.toml").write_text('[project]\nname="sample"\n', encoding="utf-8")
        wf = root / ".github" / "workflows"
        wf.mkdir(parents=True)
        (wf / "ci.yml").write_text("name: CI\n", encoding="utf-8")
        src = root / "src"
        src.mkdir()
        (src / "app.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        tests = root / "tests"
        tests.mkdir()
        (tests / "test_app.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    def test_version_command(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["version"])
        self.assertEqual(code, 0)
        self.assertIn(VERSION, buf.getvalue())

    def test_scan_json_and_fail_under_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._create_sample_repo(root)
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(["scan", str(root), "--format", "json", "--fail-under", "80"])
            self.assertEqual(code, 0)
            payload = json.loads(buf.getvalue())
            self.assertGreaterEqual(payload["health"]["score"], 80)

    def test_scan_fail_on_secrets_exits_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_key = "AKIA" + "0123456789ABCDEF"
            (root / "leak.py").write_text(f'k = "{fake_key}"\n', encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(["scan", str(root), "--fail-on-secrets", "--no-color"])
            self.assertEqual(code, 1)

    def test_arch_ai_dry_run_and_badge_commands(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._create_sample_repo(root)

            arch_buf = io.StringIO()
            with redirect_stdout(arch_buf):
                self.assertEqual(main(["arch", str(root)]), 0)
            self.assertTrue(arch_buf.getvalue().startswith("flowchart LR"))

            ai_buf = io.StringIO()
            with redirect_stdout(ai_buf):
                self.assertEqual(main(["ai", str(root), "--task", "review", "--dry-run"]), 0)
            self.assertIn("estimated_tokens=", ai_buf.getvalue())

            badge_buf = io.StringIO()
            with redirect_stdout(badge_buf):
                self.assertEqual(main(["badge", str(root)]), 0)
            self.assertIn("img.shields.io", badge_buf.getvalue())

    def test_v2_risk_clones_and_cycles_commands(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._create_sample_repo(root)
            (root / "src" / "a.py").write_text("import b\n", encoding="utf-8")
            (root / "src" / "b.py").write_text("import a\n", encoding="utf-8")

            cyc_buf = io.StringIO()
            with redirect_stdout(cyc_buf):
                code = main(["cycles", str(root), "--fail-on-cycles"])
            self.assertEqual(code, 1)
            self.assertIn("CYCLE", cyc_buf.getvalue())

            clone_buf = io.StringIO()
            with redirect_stdout(clone_buf):
                self.assertEqual(main(["clones", str(root), "--format", "json"]), 0)
            self.assertIn("duplication_pct", clone_buf.getvalue())

            risk_buf = io.StringIO()
            with redirect_stdout(risk_buf):
                self.assertEqual(main(["risk", str(root), "--format", "json"]), 0)
            self.assertIn("git_available", risk_buf.getvalue())


if __name__ == "__main__":
    unittest.main()
