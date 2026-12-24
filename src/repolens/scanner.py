""".gitignore-aware repository scanner, line classifier, and tree builder."""

from __future__ import annotations

import fnmatch
import os
from collections import defaultdict
from pathlib import Path

from repolens.complexity import analyze_polyglot_file, analyze_python_file, build_dependency_graph
from repolens.health import evaluate_health
from repolens.models import (
    FileMetrics,
    FunctionMetric,
    LanguageSummary,
    ScanResult,
    SecurityFinding,
)
from repolens.security import scan_file_security

DEFAULT_IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        "env",
        "dist",
        "build",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".tox",
        ".next",
        ".nuxt",
        "target",
        "vendor",
        "coverage",
        ".idea",
        ".vscode",
    }
)

EXTENSION_LANGUAGES: dict[str, str] = {
    ".py": "Python",
    ".pyi": "Python",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".c": "C",
    ".h": "C",
    ".cc": "C++",
    ".cpp": "C++",
    ".cxx": "C++",
    ".hpp": "C++",
    ".cs": "C#",
    ".rb": "Ruby",
    ".php": "PHP",
    ".swift": "Swift",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".sh": "Shell",
    ".bash": "Shell",
    ".zsh": "Shell",
    ".ps1": "PowerShell",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".sass": "SCSS",
    ".sql": "SQL",
    ".md": "Markdown",
    ".markdown": "Markdown",
    ".rst": "reStructuredText",
    ".json": "JSON",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".toml": "TOML",
    ".xml": "XML",
    ".txt": "Plain Text",
    ".ini": "INI",
    ".cfg": "INI",
}

FILENAME_LANGUAGES: dict[str, str] = {
    "dockerfile": "Dockerfile",
    "makefile": "Makefile",
    "justfile": "Justfile",
    "license": "Plain Text",
    ".gitignore": "Config",
    ".env.example": "Config",
}

_HASH_COMMENTS = frozenset({"Python", "Shell", "PowerShell", "Ruby", "YAML", "TOML", "Dockerfile"})
_SLASH_COMMENTS = frozenset(
    {"TypeScript", "JavaScript", "Go", "Rust", "Java", "C", "C++", "C#", "PHP", "Swift", "Kotlin"}
)
_BLOCK_SLASH_COMMENTS = _SLASH_COMMENTS | {"CSS", "SCSS"}
_SQL_COMMENTS = frozenset({"SQL"})
_HTML_COMMENTS = frozenset({"HTML", "XML"})


def detect_language(path: Path) -> str:
    """Detect the programming or markup language for a file path."""
    lower_name = path.name.lower()
    if lower_name in FILENAME_LANGUAGES:
        return FILENAME_LANGUAGES[lower_name]
    return EXTENSION_LANGUAGES.get(path.suffix.lower(), "Other")


def load_gitignore_patterns(root: Path) -> list[tuple[bool, bool, str]]:
    """Parse root .gitignore into (is_negation, is_dir_only, pattern) tuples."""
    gitignore = root / ".gitignore"
    if not gitignore.is_file():
        return []
    patterns: list[tuple[bool, bool, str]] = []
    for raw_line in gitignore.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        is_negation = line.startswith("!")
        if is_negation:
            line = line[1:].strip()
        is_dir_only = line.endswith("/")
        line = line.strip("/")
        if line:
            patterns.append((is_negation, is_dir_only, line))
    return patterns


def is_ignored(
    rel_path: str,
    is_dir: bool,
    patterns: list[tuple[bool, bool, str]],
) -> bool:
    """Evaluate simplified .gitignore patterns against a relative POSIX path."""
    posix = rel_path.replace("\\", "/")
    name = posix.rsplit("/", 1)[-1]
    ignored = False
    for is_negation, is_dir_only, pattern in patterns:
        if is_dir_only and not is_dir:
            parts = posix.split("/")[:-1]
            matched = any(fnmatch.fnmatch(part, pattern) for part in parts)
        elif "/" in pattern:
            matched = fnmatch.fnmatch(posix, pattern) or posix.startswith(f"{pattern}/")
        else:
            matched = fnmatch.fnmatch(name, pattern) or any(
                fnmatch.fnmatch(part, pattern) for part in posix.split("/")
            )
        if matched:
            ignored = not is_negation
    return ignored


def is_binary_file(path: Path) -> bool:
    """Detect binary files by inspecting the first 4 KB for NUL bytes."""
    try:
        with path.open("rb") as fh:
            chunk = fh.read(4096)
    except OSError:
        return True
    return b"\x00" in chunk


def count_lines(content: str, language: str) -> tuple[int, int, int, int]:
    """Return (total, code, comment, blank) line counts for a file."""
    lines = content.splitlines()
    if not lines:
        return 0, 0, 0, 0

    code_lines = 0
    comment_lines = 0
    blank_lines = 0
    in_block = False
    block_end = ""

    for line in lines:
        stripped = line.strip()
        if not stripped:
            blank_lines += 1
            continue

        if in_block:
            comment_lines += 1
            if block_end in stripped:
                in_block = False
            continue

        if language in _BLOCK_SLASH_COMMENTS and stripped.startswith("/*"):
            comment_lines += 1
            if "*/" not in stripped[2:]:
                in_block = True
                block_end = "*/"
            continue

        if language in _HTML_COMMENTS and stripped.startswith("<!--"):
            comment_lines += 1
            if "-->" not in stripped[4:]:
                in_block = True
                block_end = "-->"
            continue

        if (
            (language in _HASH_COMMENTS and stripped.startswith("#"))
            or (language in _SLASH_COMMENTS and stripped.startswith("//"))
            or (language in _SQL_COMMENTS and stripped.startswith("--"))
        ):
            comment_lines += 1
            continue

        code_lines += 1

    return len(lines), code_lines, comment_lines, blank_lines


def build_directory_tree(
    rel_paths: list[str], max_depth: int = 3, max_entries: int = 80
) -> str:
    """Build a compact sorted ASCII directory tree from relative POSIX paths."""
    if not rel_paths:
        return "(empty repository)"

    tree: dict[str, object] = {}
    for rel in sorted(rel_paths):
        parts = rel.replace("\\", "/").split("/")
        node = tree
        for depth, part in enumerate(parts):
            if depth >= max_depth:
                break
            existing = node.get(part)
            if not isinstance(existing, dict):
                child: dict[str, object] = {}
                node[part] = child
                node = child
            else:
                node = existing

    rendered: list[str] = []

    def render(current: dict[str, object], prefix: str) -> None:
        items = sorted(
            current.items(),
            key=lambda kv: (0 if kv[1] else 1, kv[0].lower()),
        )
        for index, (name, subtree) in enumerate(items):
            if len(rendered) >= max_entries:
                rendered.append(f"{prefix}... (truncated)")
                return
            is_last = index == len(items) - 1
            connector = "`-- " if is_last else "|-- "
            rendered.append(f"{prefix}{connector}{name}")
            if isinstance(subtree, dict) and subtree:
                extension = "    " if is_last else "|   "
                render(subtree, prefix + extension)

    render(tree, "")
    return "\n".join(rendered)


def scan_repository(
    root_path: str | Path,
    max_file_bytes: int = 2 * 1024 * 1024,
    top_hotspots: int = 10,
) -> ScanResult:
    """Run full deterministic repository analysis."""
    root = Path(root_path).resolve()
    if not root.exists():
        raise FileNotFoundError(f"Path does not exist: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"Path is not a directory: {root}")

    patterns = load_gitignore_patterns(root)
    files: list[FileMetrics] = []
    all_functions: list[FunctionMetric] = []
    all_findings: list[SecurityFinding] = []
    rel_paths: list[str] = []

    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root)
        kept_dirs: list[str] = []
        for dirname in sorted(dirnames):
            if dirname in DEFAULT_IGNORED_DIRS:
                continue
            cand_rel = (rel_dir / dirname).as_posix() if rel_dir != Path(".") else dirname
            if is_ignored(cand_rel, True, patterns):
                continue
            kept_dirs.append(dirname)
        dirnames[:] = kept_dirs

        for filename in sorted(filenames):
            file_path = Path(dirpath) / filename
            rel_posix = file_path.relative_to(root).as_posix()
            if is_ignored(rel_posix, False, patterns):
                continue
            try:
                size_bytes = file_path.stat().st_size
            except OSError:
                continue
            if size_bytes > max_file_bytes or is_binary_file(file_path):
                continue

            try:
                content = file_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            language = detect_language(file_path)
            total_l, code_l, comment_l, blank_l = count_lines(content, language)

            if language == "Python":
                functions, class_count, imports = analyze_python_file(content, rel_posix)
            else:
                functions, class_count, imports = analyze_polyglot_file(
                    content, rel_posix, language
                )

            all_functions.extend(functions)
            all_findings.extend(scan_file_security(content, rel_posix, language))
            rel_paths.append(rel_posix)
            files.append(
                FileMetrics(
                    path=rel_posix,
                    language=language,
                    total_lines=total_l,
                    code_lines=code_l,
                    comment_lines=comment_l,
                    blank_lines=blank_l,
                    size_bytes=size_bytes,
                    functions=functions,
                    class_count=class_count,
                    imports=imports,
                )
            )

    total_lines = sum(f.total_lines for f in files)
    total_code = sum(f.code_lines for f in files)
    total_comment = sum(f.comment_lines for f in files)
    total_blank = sum(f.blank_lines for f in files)

    lang_buckets: dict[str, list[FileMetrics]] = defaultdict(list)
    for file in files:
        lang_buckets[file.language].append(file)

    denom = max(1, total_code)
    languages = sorted(
        (
            LanguageSummary(
                language=lang,
                files=len(items),
                code_lines=sum(i.code_lines for i in items),
                comment_lines=sum(i.comment_lines for i in items),
                blank_lines=sum(i.blank_lines for i in items),
                percentage=(sum(i.code_lines for i in items) / denom) * 100.0,
            )
            for lang, items in lang_buckets.items()
        ),
        key=lambda item: (-item.code_lines, item.language),
    )

    sorted_functions = sorted(
        all_functions,
        key=lambda fn: (-fn.cyclomatic_complexity, -fn.line_count, fn.file_path, fn.lineno),
    )
    hotspots = tuple(sorted_functions[: max(0, top_hotspots)])
    dependencies = build_dependency_graph(files)
    health = evaluate_health(root, files, sorted_functions, all_findings)
    tree = build_directory_tree(rel_paths)

    return ScanResult(
        root=str(root),
        total_files=len(files),
        total_lines=total_lines,
        total_code_lines=total_code,
        total_comment_lines=total_comment,
        total_blank_lines=total_blank,
        languages=tuple(languages),
        files=tuple(files),
        hotspots=hotspots,
        security_findings=tuple(all_findings),
        dependencies=dependencies,
        health=health,
        tree=tree,
    )
