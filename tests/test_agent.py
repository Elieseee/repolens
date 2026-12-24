"""Tests for the grounded AI architect prompt builder and provider resolver."""

from __future__ import annotations

import unittest

from repolens.agent import (
    AgentConfigError,
    build_agent_context,
    estimate_tokens,
    resolve_provider,
)
from repolens.models import HealthReport, LanguageSummary, ScanResult


class AgentTests(unittest.TestCase):
    def _sample_result(self) -> ScanResult:
        return ScanResult(
            root="/workspace/demo",
            total_files=3,
            total_lines=100,
            total_code_lines=80,
            total_comment_lines=10,
            total_blank_lines=10,
            languages=(LanguageSummary("Python", 3, 80, 10, 10, 100.0),),
            files=(),
            hotspots=(),
            security_findings=(),
            dependencies=(),
            health=HealthReport(95, "A+", (), ()),
            tree="|-- app.py",
        )

    def test_build_agent_context_all_tasks(self) -> None:
        result = self._sample_result()
        for task in ("review", "onboard", "refactor", "readme"):
            prompt = build_agent_context(result, task=task)
            self.assertIn("RepoLens AI Architect", prompt.system)
            self.assertIn("## Summary", prompt.user)
            self.assertGreater(prompt.estimated_tokens, 0)

    def test_unsupported_task_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            build_agent_context(self._sample_result(), task="invalid")

    def test_resolve_provider_priority_and_missing_error(self) -> None:
        self.assertEqual(resolve_provider("auto", {"GEMINI_API_KEY": "x"}), "gemini")
        self.assertEqual(resolve_provider("auto", {"OPENAI_API_KEY": "x"}), "openai")
        self.assertEqual(resolve_provider("auto", {"ANTHROPIC_API_KEY": "x"}), "anthropic")
        self.assertEqual(resolve_provider("ollama", {}), "ollama")
        with self.assertRaises(AgentConfigError):
            resolve_provider("auto", {})

    def test_estimate_tokens(self) -> None:
        self.assertEqual(estimate_tokens(""), 1)
        self.assertEqual(estimate_tokens("a" * 400), 100)


if __name__ == "__main__":
    unittest.main()
