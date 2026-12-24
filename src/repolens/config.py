"""Configuration loader supporting `.repolens.toml` and `[tool.repolens]`."""

from __future__ import annotations

import ast
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_MAX_FILE_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class RepoLensConfig:
    """Repository-level analysis configuration."""

    exclude: tuple[str, ...] = ()
    fail_under: int | None = None
    max_complexity: int = 15
    max_function_lines: int = 80
    disabled_rules: frozenset[str] = frozenset()
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES


def _parse_scalar(raw: str) -> Any:
    value = raw.strip()
    lower = value.lower()
    if lower == "true":
        return True
    if lower == "false":
        return False
    if (value.startswith('"') and value.endswith('"')) or (
        value.startswith("'") and value.endswith("'")
    ):
        return value[1:-1]
    if value.startswith("[") and value.endswith("]"):
        parsed = ast.literal_eval(value)
        if isinstance(parsed, list):
            return [str(item) for item in parsed]
    try:
        return int(value)
    except ValueError:
        return value


def _strip_comment(line: str) -> str:
    in_quote: str | None = None
    for idx, ch in enumerate(line):
        if ch in ('"', "'") and (idx == 0 or line[idx - 1] != "\\"):
            in_quote = None if in_quote == ch else (ch if in_quote is None else in_quote)
        elif ch == "#" and in_quote is None:
            return line[:idx].strip()
    return line.strip()


def parse_simple_toml(text: str) -> dict[str, Any]:
    """Parse a focused TOML subset (sections, comments, scalars, string lists)."""
    data: dict[str, Any] = {}
    section = data
    pending_key: str | None = None
    pending_value: list[str] = []

    for raw_line in text.splitlines():
        line = _strip_comment(raw_line)
        if not line:
            continue

        if pending_key is not None:
            pending_value.append(line)
            combined = " ".join(pending_value)
            if combined.endswith("]"):
                section[pending_key] = _parse_scalar(combined)
                pending_key = None
                pending_value = []
            continue

        if line.startswith("[") and line.endswith("]"):
            header = line[1:-1].strip()
            current = data
            for part in header.split("."):
                nested = current.get(part)
                if not isinstance(nested, dict):
                    nested = {}
                    current[part] = nested
                current = nested
            section = current
            continue

        if "=" not in line:
            continue
        key, val = (part.strip() for part in line.split("=", 1))
        if val.startswith("[") and not val.endswith("]"):
            pending_key = key
            pending_value = [val]
        else:
            section[key] = _parse_scalar(val)

    return data


def _read_toml(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    if sys.version_info >= (3, 11):
        import tomllib

        parsed = tomllib.loads(text)
        return dict(parsed)
    return parse_simple_toml(text)


def _to_int(value: Any, default: int) -> int:
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value
    return default


def _to_str_tuple(value: Any) -> tuple[str, ...]:
    if isinstance(value, list):
        return tuple(str(item).strip() for item in value if str(item).strip())
    return ()


def load_config(root: Path) -> RepoLensConfig:
    """Load configuration from `.repolens.toml` or `[tool.repolens]` in `pyproject.toml`."""
    section: dict[str, Any] = {}
    dedicated = root / ".repolens.toml"
    pyproject = root / "pyproject.toml"

    try:
        if dedicated.is_file():
            raw = _read_toml(dedicated)
            nested = raw.get("repolens")
            section = nested if isinstance(nested, dict) else raw
        elif pyproject.is_file():
            raw = _read_toml(pyproject)
            tool = raw.get("tool")
            if isinstance(tool, dict) and isinstance(tool.get("repolens"), dict):
                section = tool["repolens"]
    except (OSError, ValueError, SyntaxError):
        return RepoLensConfig()

    fail_raw = section.get("fail_under")
    fail_under = (
        fail_raw if isinstance(fail_raw, int) and not isinstance(fail_raw, bool) else None
    )
    max_cc = max(1, _to_int(section.get("max_complexity"), 15))
    max_lines = max(10, _to_int(section.get("max_function_lines"), 80))
    max_bytes = max(1024, _to_int(section.get("max_file_bytes"), DEFAULT_MAX_FILE_BYTES))
    exclude = _to_str_tuple(section.get("exclude"))
    disabled = frozenset(_to_str_tuple(section.get("disabled_rules")))

    return RepoLensConfig(
        exclude=exclude,
        fail_under=fail_under,
        max_complexity=max_cc,
        max_function_lines=max_lines,
        disabled_rules=disabled,
        max_file_bytes=max_bytes,
    )
