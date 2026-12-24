"""Grounded prompt builder and zero-dependency multi-LLM HTTP client."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from repolens.models import ScanResult

_TASK_INSTRUCTIONS: dict[str, str] = {
    "review": (
        "Provide a concise, senior-level architectural and code quality review. Highlight "
        "strengths, structural risks, complexity hotspots, security concerns, and the top "
        "5 highest-leverage improvements."
    ),
    "onboard": (
        "Write a crisp developer onboarding guide explaining the repository layout, key "
        "modules, internal dependency flow, entry points, and where to make common changes."
    ),
    "refactor": (
        "Produce a prioritized, step-by-step refactoring plan targeting the highest "
        "cyclomatic complexity hotspots while preserving public contracts and testability."
    ),
    "readme": (
        "Draft a polished, production-grade README.md with overview, features, installation, "
        "usage examples, architecture summary, and development workflow grounded strictly in "
        "the repository facts provided."
    ),
}

_ENTRY_CANDIDATES = (
    "pyproject.toml",
    "package.json",
    "Cargo.toml",
    "go.mod",
    "README.md",
)


@dataclass(frozen=True)
class AgentPrompt:
    """Grounded system and user prompt pair with token estimate."""

    system: str
    user: str
    estimated_tokens: int


class AgentConfigError(RuntimeError):
    """Raised when no usable LLM provider credentials or configuration are available."""


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~4 characters per token)."""
    return max(1, len(text) // 4)


def _read_excerpt(path: Path, limit: int = 1600) -> str:
    if not path.is_file():
        return ""
    content = path.read_text(encoding="utf-8", errors="ignore").strip()
    if len(content) > limit:
        return content[:limit] + "\n... (truncated)"
    return content


def _format_sections(result: ScanResult, instruction: str) -> list[str]:
    sections: list[str] = [
        f"## Task\n{instruction}",
        (
            "## Summary\n"
            f"- Root: {Path(result.root).name}\n"
            f"- Files: {result.total_files}\n"
            f"- Code LOC: {result.total_code_lines}\n"
            f"- Health Score: {result.health.score}/100 ({result.health.grade})"
        ),
        "## Directory Tree\n```text\n" + result.tree + "\n```",
    ]
    if result.languages:
        lang_lines = [
            f"- {lang.language}: {lang.files} files, {lang.code_lines} LOC ({lang.percentage:.1f}%)"
            for lang in result.languages[:10]
        ]
        sections.append("## Languages\n" + "\n".join(lang_lines))
    if result.health.checks:
        check_lines = [
            f"- {c.category}: {c.score:.1f}/{c.max_score:.0f} ({c.detail})"
            for c in result.health.checks
        ]
        sections.append("## Health Checks\n" + "\n".join(check_lines))
    if result.hotspots:
        hs_lines = [
            f"- {fn.file_path}:{fn.lineno} `{fn.name}` (CC={fn.cyclomatic_complexity}, "
            f"{fn.line_count} lines, nesting={fn.max_nesting})"
            for fn in result.hotspots[:10]
        ]
        sections.append("## Complexity Hotspots\n" + "\n".join(hs_lines))
    if result.security_findings:
        sec_lines = [
            f"- [{f.severity}] {f.rule_id} {f.file_path}:{f.line} -- {f.title} ({f.snippet})"
            for f in result.security_findings[:15]
        ]
        sections.append("## Security Findings (Redacted)\n" + "\n".join(sec_lines))
    if result.dependencies:
        dep_lines = [f"- {e.source} -> {e.target}" for e in result.dependencies[:40]]
        sections.append("## Internal Dependencies\n" + "\n".join(dep_lines))
    return sections


def _collect_excerpts(root: Path, budget: int) -> list[str]:
    blocks: list[str] = []
    remaining = budget
    for rel in _ENTRY_CANDIDATES:
        if remaining < 200:
            break
        excerpt = _read_excerpt(root / rel, limit=min(1600, remaining))
        if excerpt:
            block = f"### {rel}\n```text\n{excerpt}\n```"
            blocks.append(block)
            remaining -= len(block)
    return blocks


def build_agent_context(result: ScanResult, task: str, max_chars: int = 24000) -> AgentPrompt:
    """Construct a deterministic, redacted prompt grounded in repository facts."""
    instruction = _TASK_INSTRUCTIONS.get(task)
    if instruction is None:
        supported = ", ".join(sorted(_TASK_INSTRUCTIONS.keys()))
        raise ValueError(f"Unsupported task '{task}'. Choose from: {supported}")

    system_prompt = (
        "You are RepoLens AI Architect, a staff-level software engineer. "
        "Base every statement strictly on the provided repository analysis. "
        "Do not invent files, metrics, or APIs that are not shown."
    )
    sections = _format_sections(result, instruction)
    budget = max(0, max_chars - sum(len(s) for s in sections))
    excerpts = _collect_excerpts(Path(result.root), budget)
    if excerpts:
        sections.append("## Key File Excerpts\n" + "\n\n".join(excerpts))

    user_prompt = "\n\n".join(sections)
    if len(user_prompt) > max_chars:
        user_prompt = user_prompt[:max_chars] + "\n... (context truncated)"

    return AgentPrompt(
        system=system_prompt,
        user=user_prompt,
        estimated_tokens=estimate_tokens(system_prompt + user_prompt),
    )


def resolve_provider(requested: str, env: Mapping[str, str] | None = None) -> str:
    """Resolve the active LLM provider from flag and environment variables."""
    source = os.environ if env is None else env
    choice = requested.lower()
    if choice != "auto":
        return choice

    if source.get("GEMINI_API_KEY"):
        return "gemini"
    if source.get("OPENAI_API_KEY"):
        return "openai"
    if source.get("ANTHROPIC_API_KEY"):
        return "anthropic"

    raise AgentConfigError(
        "No LLM API key detected. Set GEMINI_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY, "
        "use --provider ollama for local inference, or pass --dry-run to inspect the prompt."
    )


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            raw = response.read().decode("utf-8")
            parsed: Any = json.loads(raw)
            if not isinstance(parsed, dict):
                raise RuntimeError("Unexpected non-object JSON response from LLM provider.")
            return parsed
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"LLM API error (HTTP {exc.code}): {body[:300]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error contacting LLM provider: {exc.reason}") from exc


def invoke_provider(
    prompt: AgentPrompt,
    provider: str,
    model: str | None = None,
    env: Mapping[str, str] | None = None,
) -> str:
    """Invoke the selected LLM provider using Python's standard HTTP stack."""
    source = os.environ if env is None else env
    active = resolve_provider(provider, source)

    if active == "openai":
        api_key = source.get("OPENAI_API_KEY", "")
        if not api_key:
            raise AgentConfigError("OPENAI_API_KEY is not set.")
        base_url = source.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        payload: dict[str, Any] = {
            "model": model or "gpt-4o-mini",
            "messages": [
                {"role": "system", "content": prompt.system},
                {"role": "user", "content": prompt.user},
            ],
            "temperature": 0.2,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }
        res = _post_json(f"{base_url}/chat/completions", payload, headers)
        return str(res["choices"][0]["message"]["content"])

    if active == "anthropic":
        api_key = source.get("ANTHROPIC_API_KEY", "")
        if not api_key:
            raise AgentConfigError("ANTHROPIC_API_KEY is not set.")
        payload = {
            "model": model or "claude-3-5-sonnet-latest",
            "max_tokens": 2048,
            "system": prompt.system,
            "messages": [{"role": "user", "content": prompt.user}],
        }
        headers = {
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        }
        res = _post_json("https://api.anthropic.com/v1/messages", payload, headers)
        return str(res["content"][0]["text"])

    if active == "gemini":
        api_key = source.get("GEMINI_API_KEY", "")
        if not api_key:
            raise AgentConfigError("GEMINI_API_KEY is not set.")
        chosen_model = model or "gemini-2.5-flash"
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{chosen_model}:generateContent?key={api_key}"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": prompt.system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt.user}]}],
        }
        res = _post_json(url, payload, {"Content-Type": "application/json"})
        return str(res["candidates"][0]["content"]["parts"][0]["text"])

    if active == "ollama":
        host = source.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
        payload = {
            "model": model or "llama3.1",
            "stream": False,
            "messages": [
                {"role": "system", "content": prompt.system},
                {"role": "user", "content": prompt.user},
            ],
        }
        res = _post_json(f"{host}/api/chat", payload, {"Content-Type": "application/json"})
        return str(res["message"]["content"])

    raise AgentConfigError(
        f"Unknown provider '{active}'. Supported: auto, openai, anthropic, gemini, ollama."
    )
