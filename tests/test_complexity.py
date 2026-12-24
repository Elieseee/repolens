"""Tests for Python AST complexity, polyglot heuristics, and dependency graphs."""

from __future__ import annotations

import unittest

from repolens.complexity import (
    analyze_polyglot_file,
    analyze_python_file,
    build_dependency_graph,
)
from repolens.models import FileMetrics


class ComplexityTests(unittest.TestCase):
    def test_python_cyclomatic_complexity_and_nesting(self) -> None:
        source = (
            "import os\n"
            "from pathlib import Path\n\n"
            "class Service:\n"
            "    def process(self, items, flag=False):\n"
            "        total = 0\n"
            "        for item in items:\n"
            "            if item > 0 and flag:\n"
            "                total += item\n"
            "            elif item < 0:\n"
            "                total -= item\n"
            "        return total\n"
        )
        functions, class_count, imports = analyze_python_file(source, "src/service.py")
        self.assertEqual(class_count, 1)
        self.assertEqual(imports, ("os", "pathlib"))
        self.assertEqual(len(functions), 1)
        fn = functions[0]
        self.assertEqual(fn.name, "Service.process")
        # base 1 + for 1 + if 1 + and 1 + elif 1 = 5
        self.assertEqual(fn.cyclomatic_complexity, 5)
        self.assertEqual(fn.max_nesting, 2)
        self.assertEqual(fn.arg_count, 3)

    def test_python_syntax_error_is_handled_gracefully(self) -> None:
        functions, class_count, imports = analyze_python_file("def broken(:\n", "bad.py")
        self.assertEqual(functions, ())
        self.assertEqual(class_count, 0)
        self.assertEqual(imports, ())

    def test_polyglot_typescript_analysis(self) -> None:
        ts_source = (
            "import { helper } from './helper';\n\n"
            "export class Engine {}\n\n"
            "export function run(x: number, y: number): number {\n"
            "  if (x > 0 && y > 0) {\n"
            "    return helper(x + y);\n"
            "  }\n"
            "  return 0;\n"
            "}\n"
        )
        functions, class_count, imports = analyze_polyglot_file(
            ts_source, "src/engine.ts", "TypeScript"
        )
        self.assertEqual(class_count, 1)
        self.assertIn("./helper", imports)
        self.assertEqual(len(functions), 1)
        self.assertEqual(functions[0].name, "run")
        self.assertGreaterEqual(functions[0].cyclomatic_complexity, 3)

    def test_build_dependency_graph_python_and_ts(self) -> None:
        files = [
            FileMetrics(
                path="src/app/main.py",
                language="Python",
                total_lines=10,
                code_lines=8,
                comment_lines=0,
                blank_lines=2,
                size_bytes=120,
                imports=("app.utils", "os"),
            ),
            FileMetrics(
                path="src/app/utils.py",
                language="Python",
                total_lines=10,
                code_lines=8,
                comment_lines=0,
                blank_lines=2,
                size_bytes=100,
                imports=(),
            ),
            FileMetrics(
                path="web/index.ts",
                language="TypeScript",
                total_lines=10,
                code_lines=8,
                comment_lines=0,
                blank_lines=2,
                size_bytes=110,
                imports=("./helper",),
            ),
            FileMetrics(
                path="web/helper.ts",
                language="TypeScript",
                total_lines=10,
                code_lines=8,
                comment_lines=0,
                blank_lines=2,
                size_bytes=90,
                imports=(),
            ),
        ]
        edges = build_dependency_graph(files)
        edge_pairs = {(e.source, e.target) for e in edges}
        self.assertIn(("src/app/main.py", "src/app/utils.py"), edge_pairs)
        self.assertIn(("web/index.ts", "web/helper.ts"), edge_pairs)


if __name__ == "__main__":
    unittest.main()
