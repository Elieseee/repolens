"""Tests for Mermaid architecture diagram generation."""

from __future__ import annotations

import unittest

from repolens.diagram import generate_mermaid
from repolens.models import DependencyEdge, FileMetrics, HealthReport, ScanResult


class DiagramTests(unittest.TestCase):
    def _base_result(self, edges: tuple[DependencyEdge, ...]) -> ScanResult:
        return ScanResult(
            root="/repo/sample",
            total_files=2,
            total_lines=20,
            total_code_lines=16,
            total_comment_lines=2,
            total_blank_lines=2,
            languages=(),
            files=(
                FileMetrics("src/a.py", "Python", 10, 8, 1, 1, 100),
                FileMetrics("src/b.py", "Python", 10, 8, 1, 1, 100),
            ),
            hotspots=(),
            security_findings=(),
            dependencies=edges,
            health=HealthReport(90, "A", (), ()),
            tree="|-- src",
        )

    def test_generates_subgraph_flowchart_for_dependencies(self) -> None:
        result = self._base_result((DependencyEdge("src/a.py", "src/b.py"),))
        mermaid = generate_mermaid(result, direction="TD")
        self.assertTrue(mermaid.startswith("flowchart TD\n"))
        self.assertIn("subgraph", mermaid)
        self.assertIn("src_a_py --> src_b_py", mermaid)

    def test_falls_back_to_directory_overview_without_edges(self) -> None:
        result = self._base_result(())
        mermaid = generate_mermaid(result, direction="LR")
        self.assertTrue(mermaid.startswith("flowchart LR\n"))
        self.assertIn("src (2 files)", mermaid)


if __name__ == "__main__":
    unittest.main()
