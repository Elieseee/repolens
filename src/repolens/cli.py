"""Command-line interface for RepoLens."""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

from repolens.agent import AgentConfigError, build_agent_context, invoke_provider
from repolens.config import load_config
from repolens.diagram import generate_mermaid
from repolens.diff import scan_diff
from repolens.formatters import (
    format_badge,
    format_json,
    format_markdown,
    format_sarif,
    format_terminal,
)
from repolens.html_report import format_html
from repolens.models import ScanResult
from repolens.scanner import scan_repository

VERSION = "1.2.0"
_FORMATS = ("terminal", "json", "markdown", "sarif", "html")


def _configure_stdio() -> None:
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8", errors="replace")


def _emit_output(text: str, output_path: str | None) -> None:
    if output_path:
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


def _render_result(result: ScanResult, fmt: str, no_color: bool, output: str | None) -> str:
    if fmt == "json":
        return format_json(result)
    if fmt == "markdown":
        return format_markdown(result)
    if fmt == "sarif":
        return format_sarif(result)
    if fmt == "html":
        return format_html(result)
    return format_terminal(result, color=not no_color and not output)


def _add_report_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("path", nargs="?", default=".", help="Path to repository root.")
    parser.add_argument(
        "--format",
        choices=_FORMATS,
        default="terminal",
        dest="output_format",
        help="Report output format.",
    )
    parser.add_argument("--output", "-o", help="Write report to a file instead of stdout.")
    parser.add_argument(
        "--fail-under",
        type=int,
        default=None,
        help="Exit non-zero if health score is below this threshold (0-100).",
    )
    parser.add_argument(
        "--fail-on-secrets",
        action="store_true",
        help="Exit non-zero if any security finding is detected.",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=10,
        help="Maximum number of complexity hotspots to include.",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI color sequences in terminal output.",
    )


def build_parser() -> argparse.ArgumentParser:
    """Create the top-level RepoLens argument parser."""
    parser = argparse.ArgumentParser(
        prog="repolens",
        description="Hybrid static analysis and multi-LLM codebase intelligence CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    scan_cmd = sub.add_parser("scan", help="Analyze a repository and print a report.")
    _add_report_flags(scan_cmd)

    diff_cmd = sub.add_parser("diff", help="Audit only files changed in Git working tree or PR.")
    _add_report_flags(diff_cmd)
    diff_cmd.add_argument("--base", default="HEAD", help="Base Git ref (e.g. origin/main).")
    diff_cmd.add_argument("--staged", action="store_true", help="Inspect only staged changes.")
    diff_cmd.add_argument(
        "--max-complexity",
        type=int,
        default=None,
        help="Override max cyclomatic complexity threshold.",
    )

    arch_cmd = sub.add_parser("arch", help="Generate a Mermaid architecture graph.")
    arch_cmd.add_argument("path", nargs="?", default=".", help="Path to repository root.")
    arch_cmd.add_argument(
        "--direction",
        choices=("LR", "TD"),
        default="LR",
        help="Flowchart orientation.",
    )
    arch_cmd.add_argument("--max-nodes", type=int, default=40, help="Maximum graph nodes.")
    arch_cmd.add_argument("--output", "-o", help="Write Mermaid graph to a file.")

    ai_cmd = sub.add_parser("ai", help="Run the grounded multi-LLM architect agent.")
    ai_cmd.add_argument("path", nargs="?", default=".", help="Path to repository root.")
    ai_cmd.add_argument(
        "--task",
        choices=("review", "onboard", "refactor", "readme"),
        default="review",
        help="Analysis workflow to execute.",
    )
    ai_cmd.add_argument(
        "--provider",
        choices=("auto", "openai", "anthropic", "gemini", "ollama"),
        default="auto",
        help="LLM provider backend.",
    )
    ai_cmd.add_argument("--model", help="Override the default model for the chosen provider.")
    ai_cmd.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the grounded prompt and estimated token count without calling an API.",
    )
    ai_cmd.add_argument("--output", "-o", help="Write agent output to a file.")

    badge_cmd = sub.add_parser("badge", help="Print a shields.io Markdown health badge.")
    badge_cmd.add_argument("path", nargs="?", default=".", help="Path to repository root.")

    sub.add_parser("version", help="Show RepoLens version.")
    return parser


def _handle_scan(args: argparse.Namespace) -> int:
    cfg = load_config(Path(args.path).resolve())
    result = scan_repository(args.path, top_hotspots=args.top, config=cfg)
    rendered = _render_result(result, args.output_format, args.no_color, args.output)
    _emit_output(rendered, args.output)

    threshold = cfg.fail_under if args.fail_under is None else args.fail_under
    if args.fail_on_secrets and result.security_findings:
        return 1
    if threshold is not None and result.health.score < threshold:
        return 1
    return 0


def _handle_diff(args: argparse.Namespace) -> int:
    cfg = load_config(Path(args.path).resolve())
    if args.max_complexity is not None:
        cfg = replace(cfg, max_complexity=max(1, args.max_complexity))
    result = scan_diff(
        args.path,
        base_ref=args.base,
        staged=args.staged,
        top_hotspots=args.top,
        config=cfg,
    )
    rendered = _render_result(result, args.output_format, args.no_color, args.output)
    _emit_output(rendered, args.output)

    if args.fail_on_secrets and result.security_findings:
        return 1
    if args.fail_under is not None and result.health.score < args.fail_under:
        return 1
    return 0


def _handle_arch(args: argparse.Namespace) -> int:
    result = scan_repository(args.path)
    mermaid = generate_mermaid(result, direction=args.direction, max_nodes=args.max_nodes)
    _emit_output(mermaid, args.output)
    return 0


def _handle_ai(args: argparse.Namespace) -> int:
    result = scan_repository(args.path)
    prompt = build_agent_context(result, task=args.task)
    if args.dry_run:
        output = (
            f"# RepoLens AI Dry Run (task={args.task}, "
            f"estimated_tokens={prompt.estimated_tokens})\n\n"
            f"## System Prompt\n{prompt.system}\n\n"
            f"## User Prompt\n{prompt.user}\n"
        )
        _emit_output(output, args.output)
        return 0
    try:
        answer = invoke_provider(prompt, provider=args.provider, model=args.model)
    except (AgentConfigError, RuntimeError) as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2
    _emit_output(answer.rstrip() + "\n", args.output)
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint returning a POSIX exit code."""
    _configure_stdio()
    args = build_parser().parse_args(argv)
    try:
        if args.command == "version":
            sys.stdout.write(f"repolens {VERSION}\n")
            return 0
        if args.command == "scan":
            return _handle_scan(args)
        if args.command == "diff":
            return _handle_diff(args)
        if args.command == "arch":
            return _handle_arch(args)
        if args.command == "ai":
            return _handle_ai(args)
        if args.command == "badge":
            _emit_output(format_badge(scan_repository(args.path)) + "\n", None)
            return 0
    except (FileNotFoundError, NotADirectoryError, ValueError, RuntimeError) as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2
    return 0
