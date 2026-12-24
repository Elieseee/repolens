"""Zero-dependency normalized duplicate code block detector."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

from repolens.health import _is_test_file
from repolens.models import DuplicateBlock, DuplicationReport, FileMetrics

_CODE_LANGUAGES = frozenset(
    {"Python", "TypeScript", "JavaScript", "Go", "Rust", "Java", "C#", "C", "C++"}
)
_WHITESPACE_RE = re.compile(r"\s+")
_SKIP_PREFIXES = ("#", "//", "/*", "*", "import ", "from ", "export type ", "using ")
_MAX_BLOCKS = 25


def _normalize_lines(content: str) -> list[tuple[int, str]]:
    """Return list of (1-based lineno, normalized_text) for meaningful lines."""
    result: list[tuple[int, str]] = []
    for lineno, raw in enumerate(content.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped or len(stripped) < 4:
            continue
        if stripped.startswith(_SKIP_PREFIXES):
            continue
        if stripped in ("{", "}", "};", ");", "pass", "return", "break", "continue"):
            continue
        normalized = _WHITESPACE_RE.sub(" ", stripped).rstrip(";")
        result.append((lineno, normalized))
    return result


def _collect_window_hits(
    root: Path,
    files: Sequence[FileMetrics],
    min_lines: int,
) -> tuple[dict[str, list[tuple[str, int, str]]], int]:
    """Hash rolling normalized line windows across code files."""
    buckets: dict[str, list[tuple[str, int, str]]] = defaultdict(list)
    total_code_lines = 0

    for file in files:
        if file.language not in _CODE_LANGUAGES or _is_test_file(file.path):
            continue
        total_code_lines += file.code_lines
        full_path = root / file.path
        if not full_path.is_file():
            continue
        content = full_path.read_text(encoding="utf-8", errors="ignore")
        norm = _normalize_lines(content)
        if len(norm) < min_lines:
            continue
        for idx in range(len(norm) - min_lines + 1):
            window = norm[idx : idx + min_lines]
            joined = "\n".join(text for _, text in window)
            digest = hashlib.sha256(joined.encode("utf-8")).hexdigest()[:20]
            preview = window[0][1][:80]
            buckets[digest].append((file.path, window[0][0], preview))

    return buckets, total_code_lines


def _merge_matches(
    buckets: dict[str, list[tuple[str, int, str]]],
    min_lines: int,
) -> list[DuplicateBlock]:
    """Collapse matching rolling windows into non-overlapping duplicate blocks."""
    seen_pairs: dict[tuple[str, str], list[tuple[int, int, int, str]]] = defaultdict(list)

    for hits in buckets.values():
        if len(hits) < 2 or len(hits) > 12:
            continue
        first_file, first_line, preview = hits[0]
        for other_file, other_line, _ in hits[1:]:
            if first_file == other_file and abs(first_line - other_line) < min_lines:
                continue
            pair = (first_file, other_file)
            if first_file > other_file:
                pair = (other_file, first_file)
                la, lb = other_line, first_line
            else:
                la, lb = first_line, other_line
            seen_pairs[pair].append((la, lb, min_lines, preview))

    blocks: list[DuplicateBlock] = []
    for (file_a, file_b), entries in seen_pairs.items():
        entries.sort(key=lambda e: (e[0], e[1]))
        cur_a, cur_b, cur_len, cur_preview = entries[0]
        for la, lb, length, preview in entries[1:]:
            if la <= cur_a + cur_len and lb <= cur_b + cur_len:
                cur_len = max(cur_len, (la - cur_a) + length)
            else:
                blocks.append(DuplicateBlock(file_a, cur_a, file_b, cur_b, cur_len, cur_preview))
                cur_a, cur_b, cur_len, cur_preview = la, lb, length, preview
        blocks.append(DuplicateBlock(file_a, cur_a, file_b, cur_b, cur_len, cur_preview))

    blocks.sort(key=lambda b: (-b.line_count, b.file_a, b.line_a))
    return blocks


def detect_duplicates(
    root: Path,
    files: Sequence[FileMetrics],
    min_lines: int = 8,
) -> DuplicationReport:
    """Detect duplicated normalized code blocks across non-test source files."""
    effective_min = max(4, min_lines)
    buckets, total_code_lines = _collect_window_hits(root, files, effective_min)
    blocks = _merge_matches(buckets, effective_min)
    dup_lines = sum(b.line_count for b in blocks)
    pct = (dup_lines / max(1, total_code_lines)) * 100.0 if total_code_lines > 0 else 0.0
    return DuplicationReport(
        blocks=tuple(blocks[:_MAX_BLOCKS]),
        duplicated_lines=dup_lines,
        duplication_pct=round(min(100.0, pct), 2),
    )
