"""Command-line interface for RepoLens."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from repolens.agent import AgentConfigError, build_agent_context, invoke_provider
from repolens.diagram import generate_mermaid
from repolens.formatters import (
    format_badge,
    format_json,
    format_markdown,
    format_sarif,
    format_terminal,
)
from repolens.scanner import scan_repository

VERSION = "1.0.0"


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


def build_parser() -> argparse.ArgumentParser:
    """Create the top-level RepoLens argument parser."""
    parser = argparse.ArgumentParser(
        prog="repolens",
        description="Hybrid static analysis and multi-LLM codebase intelligence CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    scan_cmd = sub.add_parser("scan", help="Analyze a repository and print a report.")
    scan_cmd.add_argument("path", nargs="?", default=".", help="Path to repository root.")
    scan_cmd.add_argument(
        "--format",
        choices=("terminal", "json", "markdown", "sarif"),
        default="terminal",
        dest="output_format",
        help="Report output format.",
    )
    scan_cmd.add_argument("--output", "-o", help="Write report to a file instead of stdout.")
    scan_cmd.add_argument(
        "--fail-under",
        type=int,
        default=None,
        help="Exit non-zero if health score is below this threshold (0-100).",
    )
    scan_cmd.add_argument(
        "--fail-on-secrets",
        action="store_true",
        help="Exit non-zero if any security finding is detected.",
    )
    scan_cmd.add_argument(
        "--top",
        type=int,
        default=10,
        help="Maximum number of complexity hotspots to include.",
    )
    scan_cmd.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI color sequences in terminal output.",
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
    result = scan_repository(args.path, top_hotspots=args.top)
    if args.output_format == "json":
        rendered = format_json(result)
    elif args.output_format == "markdown":
        rendered = format_markdown(result)
    elif args.output_format == "sarif":
        rendered = format_sarif(result)
    else:
        rendered = format_terminal(result, color=not args.no_color and not args.output)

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


def _handle_badge(args: argparse.Namespace) -> int:
    result = scan_repository(args.path)
    _emit_output(format_badge(result) + "\n", None)
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint returning a POSIX exit code."""
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "version":
            sys.stdout.write(f"repolens {VERSION}\n")
            return 0
        if args.command == "scan":
            return _handle_scan(args)
        if args.command == "arch":
            return _handle_arch(args)
        if args.command == "ai":
            return _handle_ai(args)
        if args.command == "badge":
            return _handle_badge(args)
    except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2

    return 0
