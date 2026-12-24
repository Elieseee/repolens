"""Tests for `.repolens.toml` config loading and pure-Python TOML fallback."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from repolens.config import RepoLensConfig, load_config, parse_simple_toml
from repolens.scanner import scan_repository


class ConfigTests(unittest.TestCase):
    def test_parse_simple_toml_handles_scalars_and_multiline_lists(self) -> None:
        sample = (
            "# top comment\n"
            "fail_under = 92\n"
            "max_complexity = 12\n"
            "exclude = [\n"
            '  "docs/*",\n'
            '  "fixtures/",\n'
            "]\n"
            "[tool.repolens]\n"
            'disabled_rules = ["SEC104"]\n'
        )
        parsed = parse_simple_toml(sample)
        self.assertEqual(parsed["fail_under"], 92)
        self.assertEqual(parsed["max_complexity"], 12)
        self.assertEqual(parsed["exclude"], ["docs/*", "fixtures/"])
        self.assertEqual(parsed["tool"]["repolens"]["disabled_rules"], ["SEC104"])

    def test_load_config_from_dedicated_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".repolens.toml").write_text(
                "fail_under = 88\n"
                "max_complexity = 10\n"
                "max_function_lines = 60\n"
                'exclude = ["generated/*"]\n'
                'disabled_rules = ["SEC101"]\n',
                encoding="utf-8",
            )
            cfg = load_config(root)
            self.assertEqual(cfg.fail_under, 88)
            self.assertEqual(cfg.max_complexity, 10)
            self.assertEqual(cfg.max_function_lines, 60)
            self.assertEqual(cfg.exclude, ("generated/*",))
            self.assertIn("SEC101", cfg.disabled_rules)

    def test_load_config_falls_back_to_pyproject_tool_section(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pyproject.toml").write_text(
                '[project]\nname = "demo"\n\n[tool.repolens]\nfail_under = 85\n',
                encoding="utf-8",
            )
            cfg = load_config(root)
            self.assertEqual(cfg.fail_under, 85)

    def test_scanner_honors_disabled_rules_and_skips_lockfiles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package-lock.json").write_text('{"lockfileVersion": 3}\n', encoding="utf-8")
            (root / "app.py").write_text("x = " + "ev" + "al('1')\n", encoding="utf-8")

            cfg = RepoLensConfig(disabled_rules=frozenset({"SEC101"}))
            result = scan_repository(root, config=cfg)
            paths = {f.path for f in result.files}
            self.assertNotIn("package-lock.json", paths)
            self.assertIn("app.py", paths)
            self.assertEqual(result.security_findings, ())


if __name__ == "__main__":
    unittest.main()
