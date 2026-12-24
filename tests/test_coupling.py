"""Tests for circular dependency detection and module coupling metrics."""

from __future__ import annotations

import unittest

from repolens.coupling import analyze_coupling
from repolens.models import DependencyEdge, FileMetrics


def _fm(path: str) -> FileMetrics:
    return FileMetrics(path, "Python", 10, 8, 1, 1, 100)


class CouplingTests(unittest.TestCase):
    def test_acyclic_graph_and_instability(self) -> None:
        files = [_fm("a.py"), _fm("b.py"), _fm("c.py")]
        edges = [
            DependencyEdge("a.py", "b.py"),
            DependencyEdge("a.py", "c.py"),
            DependencyEdge("b.py", "c.py"),
        ]
        report = analyze_coupling(edges, files)
        self.assertEqual(report.cycles, ())
        self.assertEqual(report.max_fan_in, 2)
        self.assertEqual(report.max_fan_out, 2)

        by_path = {m.path: m for m in report.modules}
        self.assertEqual(by_path["c.py"].instability, 0.0)
        self.assertEqual(by_path["a.py"].instability, 1.0)
        self.assertEqual(by_path["b.py"].instability, 0.5)

    def test_detects_two_node_cycle(self) -> None:
        files = [_fm("x.py"), _fm("y.py")]
        edges = [DependencyEdge("x.py", "y.py"), DependencyEdge("y.py", "x.py")]
        report = analyze_coupling(edges, files)
        self.assertEqual(report.cycles, (("x.py", "y.py"),))

    def test_detects_three_node_cycle_canonically_deduplicated(self) -> None:
        files = [_fm("c.py"), _fm("a.py"), _fm("b.py")]
        edges = [
            DependencyEdge("c.py", "a.py"),
            DependencyEdge("a.py", "b.py"),
            DependencyEdge("b.py", "c.py"),
        ]
        report = analyze_coupling(edges, files)
        self.assertEqual(report.cycles, (("a.py", "b.py", "c.py"),))

    def test_isolated_files_omitted_and_to_dict(self) -> None:
        report = analyze_coupling([], [_fm("solo.py")])
        self.assertEqual(report.cycles, ())
        self.assertEqual(report.modules, ())
        payload = report.to_dict()
        self.assertEqual(payload["cycles"], [])
        self.assertEqual(payload["max_fan_in"], 0)


if __name__ == "__main__":
    unittest.main()
