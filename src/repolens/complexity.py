"""AST-based Python complexity analysis and polyglot import graph builder."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from repolens.models import DependencyEdge, FileMetrics, FunctionMetric

_POLYGLOT_LANGUAGES = frozenset(
    {"TypeScript", "JavaScript", "Go", "Rust", "Java", "C#", "C", "C++"}
)

_BRANCH_TOKEN_RE = re.compile(
    r"\b(?:if|else\s+if|for|while|case|catch)\b|&&|\|\||\?(?!\?)"
)

_CLASS_RE = re.compile(r"\b(?:class|struct|interface|enum)\s+[A-Za-z_]\w*")

_FUNC_PATTERNS: tuple[re.Pattern[str], ...] = (
    # JS/TS/Java/C#/C/C++ function declaration or method
    re.compile(
        r"^\s*(?:export\s+)?(?:async\s+)?(?:function\s+([A-Za-z_$]\w*)\s*\(([^)]*)\))"
    ),
    # Go func
    re.compile(r"^\s*func\s+(?:\([^)]*\)\s+)?([A-Za-z_]\w*)\s*\(([^)]*)\)"),
    # Rust fn
    re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+([A-Za-z_]\w*)\s*\(([^)]*)\)"),
    # JS/TS arrow function assigned to const/let/var
    re.compile(
        r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$]\w*)\s*=\s*(?:async\s+)?\(([^)]*)\)\s*=>"
    ),
)

_IMPORT_PATTERNS: dict[str, tuple[re.Pattern[str], ...]] = {
    "TypeScript": (
        re.compile(r"""import\s+(?:type\s+)?(?:[\s\S]*?from\s+)?["']([^"']+)["']"""),
        re.compile(r"""require\(\s*["']([^"']+)["']\s*\)"""),
        re.compile(r"""export\s+[\s\S]*?from\s+["']([^"']+)["']"""),
    ),
    "JavaScript": (
        re.compile(r"""import\s+(?:[\s\S]*?from\s+)?["']([^"']+)["']"""),
        re.compile(r"""require\(\s*["']([^"']+)["']\s*\)"""),
        re.compile(r"""export\s+[\s\S]*?from\s+["']([^"']+)["']"""),
    ),
    "Go": (re.compile(r"""^\s*"([^"]+)"\s*$""", re.MULTILINE),),
    "Rust": (re.compile(r"""^\s*(?:pub\s+)?use\s+([A-Za-z0-9_:]+)""", re.MULTILINE),),
    "Java": (re.compile(r"""^\s*import\s+(?:static\s+)?([A-Za-z0-9_.]+)""", re.MULTILINE),),
    "C#": (re.compile(r"""^\s*using\s+([A-Za-z0-9_.]+)\s*;""", re.MULTILINE),),
    "C": (re.compile(r"""^\s*#include\s+["<]([^">]+)[">]""", re.MULTILINE),),
    "C++": (re.compile(r"""^\s*#include\s+["<]([^">]+)[">]""", re.MULTILINE),),
}

_NESTING_NODES: tuple[type[ast.AST], ...] = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.With,
    ast.AsyncWith,
    ast.Try,
    ast.Match,
)


def _python_complexity_and_nesting(
    func_node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> tuple[int, int]:
    """Compute McCabe cyclomatic complexity and maximum nesting depth."""
    complexity = 1
    max_depth = 0

    def walk(node: ast.AST, depth: int) -> None:
        nonlocal complexity, max_depth
        is_elif_parent = (
            isinstance(node, ast.If)
            and len(node.orelse) == 1
            and isinstance(node.orelse[0], ast.If)
        )
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            is_elif = is_elif_parent and isinstance(node, ast.If) and child is node.orelse[0]
            next_depth = depth
            if isinstance(child, _NESTING_NODES) and not is_elif:
                next_depth = depth + 1
                if next_depth > max_depth:
                    max_depth = next_depth
            if isinstance(
                child,
                (
                    ast.If,
                    ast.For,
                    ast.AsyncFor,
                    ast.While,
                    ast.ExceptHandler,
                    ast.With,
                    ast.AsyncWith,
                    ast.IfExp,
                    ast.Assert,
                    ast.match_case,
                ),
            ):
                complexity += 1
            elif isinstance(child, ast.BoolOp):
                complexity += max(0, len(child.values) - 1)
            elif isinstance(child, ast.comprehension):
                complexity += 1 + len(child.ifs)
            walk(child, next_depth)

    walk(func_node, 0)
    return complexity, max_depth


def _count_python_args(args: ast.arguments) -> int:
    """Count total positional, keyword-only, and variadic arguments."""
    total = len(args.posonlyargs) + len(args.args) + len(args.kwonlyargs)
    if args.vararg is not None:
        total += 1
    if args.kwarg is not None:
        total += 1
    return total


def analyze_python_file(
    content: str, rel_path: str
) -> tuple[tuple[FunctionMetric, ...], int, tuple[str, ...]]:
    """Analyze a Python file using the standard library AST parser."""
    try:
        tree = ast.parse(content, filename=rel_path)
    except SyntaxError:
        return (), 0, ()

    functions: list[FunctionMetric] = []
    class_count = 0
    imports: list[str] = []

    def visit(node: ast.AST, prefix: str = "") -> None:
        nonlocal class_count
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                class_count += 1
                visit(child, f"{prefix}{child.name}.")
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                end_line = child.end_lineno or child.lineno
                line_count = max(1, end_line - child.lineno + 1)
                cc, max_nesting = _python_complexity_and_nesting(child)
                functions.append(
                    FunctionMetric(
                        name=f"{prefix}{child.name}",
                        file_path=rel_path,
                        lineno=child.lineno,
                        end_lineno=end_line,
                        line_count=line_count,
                        cyclomatic_complexity=cc,
                        max_nesting=max_nesting,
                        arg_count=_count_python_args(child.args),
                    )
                )
                visit(child, f"{prefix}{child.name}.")
            elif isinstance(child, ast.Import):
                for alias in child.names:
                    imports.append(alias.name)
            elif isinstance(child, ast.ImportFrom):
                if child.module:
                    dots = "." * child.level
                    imports.append(f"{dots}{child.module}")
                elif child.level:
                    for alias in child.names:
                        imports.append(f"{'.' * child.level}{alias.name}")

    visit(tree)
    unique_imports = tuple(dict.fromkeys(imports))
    return tuple(functions), class_count, unique_imports


def _count_args(raw_args: str) -> int:
    stripped = raw_args.strip()
    if not stripped:
        return 0
    return len([part for part in stripped.split(",") if part.strip()])


def _estimate_block_end(lines: list[str], start_idx: int) -> tuple[int, int]:
    """Estimate closing line index and max brace nesting depth for a function."""
    brace_depth = 0
    max_depth = 0
    seen_open = False
    for idx in range(start_idx, len(lines)):
        line = lines[idx]
        opens = line.count("{")
        closes = line.count("}")
        if opens > 0:
            seen_open = True
        brace_depth += opens
        if brace_depth > max_depth:
            max_depth = brace_depth
        brace_depth -= closes
        if seen_open and brace_depth <= 0:
            return idx, max(0, max_depth - 1)
    return min(len(lines) - 1, start_idx + 20), max(0, max_depth - 1)


def analyze_polyglot_file(
    content: str, rel_path: str, language: str
) -> tuple[tuple[FunctionMetric, ...], int, tuple[str, ...]]:
    """Run structural complexity and import extraction for non-Python languages."""
    if language not in _POLYGLOT_LANGUAGES:
        return (), 0, ()

    lines = content.splitlines()
    functions: list[FunctionMetric] = []
    class_count = len(_CLASS_RE.findall(content))

    for idx, line in enumerate(lines):
        for pattern in _FUNC_PATTERNS:
            match = pattern.match(line)
            if match is None:
                continue
            name = match.group(1)
            raw_args = match.group(2) if match.lastindex and match.lastindex >= 2 else ""
            end_idx, max_nesting = _estimate_block_end(lines, idx)
            body = "\n".join(lines[idx : end_idx + 1])
            complexity = 1 + len(_BRANCH_TOKEN_RE.findall(body))
            functions.append(
                FunctionMetric(
                    name=name,
                    file_path=rel_path,
                    lineno=idx + 1,
                    end_lineno=end_idx + 1,
                    line_count=max(1, end_idx - idx + 1),
                    cyclomatic_complexity=complexity,
                    max_nesting=max_nesting,
                    arg_count=_count_args(raw_args),
                )
            )
            break

    imports: list[str] = []
    for imp_pattern in _IMPORT_PATTERNS.get(language, ()):
        for match in imp_pattern.finditer(content):
            imports.append(match.group(1))

    return tuple(functions), class_count, tuple(dict.fromkeys(imports))


def _normalize_module_keys(rel_path: str) -> set[str]:
    """Generate candidate Python/JS module lookup keys for a repository file."""
    posix = rel_path.replace("\\", "/")
    path = Path(posix)
    keys: set[str] = set()
    no_ext = posix[: -len(path.suffix)] if path.suffix else posix
    keys.add(no_ext)

    stripped = no_ext
    for prefix in ("src/", "lib/", "app/"):
        if stripped.startswith(prefix):
            stripped = stripped[len(prefix) :]
            keys.add(stripped)
            break

    if path.suffix == ".py":
        dotted = stripped.replace("/", ".")
        keys.add(dotted)
        if dotted.endswith(".__init__"):
            keys.add(dotted[: -len(".__init__")])
    elif path.name in ("index.ts", "index.tsx", "index.js", "index.jsx"):
        keys.add(str(path.parent).replace("\\", "/"))
        parent_stripped = str(Path(stripped).parent).replace("\\", "/")
        if parent_stripped != ".":
            keys.add(parent_stripped)

    return keys


def _resolve_relative_import(source_path: str, target: str) -> list[str]:
    """Resolve relative JS/TS/Python import strings against source_path."""
    src_dir = Path(source_path.replace("\\", "/")).parent
    if target.startswith(".") and "/" in target:
        parts = (src_dir / target).parts
        resolved: list[str] = []
        for part in parts:
            if part in ("", "."):
                continue
            if part == "..":
                if resolved:
                    resolved.pop()
            else:
                resolved.append(part)
        candidate = "/".join(resolved)
        return [candidate]
    if target.startswith("."):
        level = len(target) - len(target.lstrip("."))
        module_part = target.lstrip(".")
        base = src_dir
        for _ in range(max(0, level - 1)):
            base = base.parent
        rel_target = "/".join(module_part.split(".")) if module_part else ""
        full = (base / rel_target).as_posix() if rel_target else base.as_posix()
        return [full.lstrip("./")]
    return [target]


def build_dependency_graph(files: list[FileMetrics]) -> tuple[DependencyEdge, ...]:
    """Resolve internal imports across repository files into sorted unique edges."""
    module_map: dict[str, str] = {}
    for file in files:
        for key in _normalize_module_keys(file.path):
            module_map.setdefault(key, file.path)

    edges: set[tuple[str, str]] = set()
    for file in files:
        for imp in file.imports:
            candidates = _resolve_relative_import(file.path, imp)
            for candidate in candidates:
                target_file = module_map.get(candidate)
                if target_file is not None and target_file != file.path:
                    edges.add((file.path, target_file))
                    break
                # Fallback for dotted submodule references (e.g. from pkg.mod import fn)
                if "." in candidate and not candidate.startswith("."):
                    parent = candidate.rsplit(".", 1)[0]
                    target_parent = module_map.get(parent)
                    if target_parent is not None and target_parent != file.path:
                        edges.add((file.path, target_parent))
                        break

    return tuple(DependencyEdge(source=s, target=t) for s, t in sorted(edges))
