"""Tests for repository scanner, .gitignore matching, and line classification."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from repolens.scanner import (
    build_directory_tree,
    count_lines,
    detect_language,
    is_ignored,
    scan_repository,
)


class ScannerTests(unittest.TestCase):
    def test_detect_language_extensions_and_filenames(self) -> None:
        self.assertEqual(detect_language(Path("app.py")), "Python")
        self.assertEqual(detect_language(Path("index.tsx")), "TypeScript")
        self.assertEqual(detect_language(Path("main.go")), "Go")
        self.assertEqual(detect_language(Path("Dockerfile")), "Dockerfile")
        self.assertEqual(detect_language(Path("Makefile")), "Makefile")
        self.assertEqual(detect_language(Path("unknown.xyz")), "Other")

    def test_count_lines_python(self) -> None:
        sample = "# header comment\n\nx = 1\n# inline\ny = 2\n"
        total, code, comments, blanks = count_lines(sample, "Python")
        self.assertEqual(total, 5)
        self.assertEqual(code, 2)
        self.assertEqual(comments, 2)
        self.assertEqual(blanks, 1)

    def test_count_lines_typescript_block_comments(self) -> None:
        sample = "/* start\n   middle\n*/\n// single\nconst x = 1;\n\n"
        total, code, comments, blanks = count_lines(sample, "TypeScript")
        self.assertEqual(total, 6)
        self.assertEqual(code, 1)
        self.assertEqual(comments, 4)
        self.assertEqual(blanks, 1)

    def test_count_lines_empty(self) -> None:
        self.assertEqual(count_lines("", "Python"), (0, 0, 0, 0))

    def test_gitignore_matching_and_negation(self) -> None:
        patterns = [
            (False, False, "*.log"),
            (True, False, "important.log"),
            (False, True, "generated"),
        ]
        self.assertTrue(is_ignored("debug.log", False, patterns))
        self.assertFalse(is_ignored("important.log", False, patterns))
        self.assertTrue(is_ignored("generated/out.py", False, patterns))
        self.assertFalse(is_ignored("src/app.py", False, patterns))

    def test_build_directory_tree(self) -> None:
        tree = build_directory_tree(["src/a.py", "src/b.py", "README.md"])
        self.assertIn("src", tree)
        self.assertIn("a.py", tree)
        self.assertIn("README.md", tree)

    def test_scan_repository_skips_binary_and_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".gitignore").write_text("*.log\n", encoding="utf-8")
            (root / "app.py").write_text("def greet():\n    return 'hi'\n", encoding="utf-8")
            (root / "debug.log").write_text("noise\n", encoding="utf-8")
            (root / "binary.dat").write_bytes(b"\x00\x01\x02\x03")
            ignored_dir = root / "node_modules"
            ignored_dir.mkdir()
            (ignored_dir / "pkg.js").write_text("console.log(1);\n", encoding="utf-8")

            result = scan_repository(root)
            paths = {f.path for f in result.files}
            self.assertIn("app.py", paths)
            self.assertNotIn("debug.log", paths)
            self.assertNotIn("binary.dat", paths)
            self.assertNotIn("node_modules/pkg.js", paths)

    def test_scan_repository_missing_path_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            scan_repository(Path("/definitely/does/not/exist/repolens-xyz"))


if __name__ == "__main__":
    unittest.main()
