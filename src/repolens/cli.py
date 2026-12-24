"""Command-line interface for RepoLens."""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

from repolens import __version__
from repolens.agent import AgentConfigError, build_agent_context, invoke_provider
from repolens.baseline import compare_with_baseline, load_baseline, save_baseline
from repolens.churn import analyze_churn_risk
from repolens.config import load_config
from repolens.coupling import analyze_coupling
from repolens.diagram import generate_mermaid
from repolens.diff import scan_diff
from repolens.duplication import detect_duplicates
from repolens.formatters import (
    format_badge,
    format_baseline_diff,
    format_clones_report,
    format_cycles_report,
    format_json,
    format_markdown,
    format_risk_report,
    format_sarif,
    format_terminal,
)
from repolens.html_report import format_html
from repolens.models import ScanResult
from repolens.scanner import scan_repository

VERSION = __version__
_FORMATS = ("terminal", "json", "markdown", "sarif", "html")
_SUB_FORMATS = ("terminal", "json", "markdown")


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


def _add_analysis_subparsers(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    base_cmd = sub.add_parser("baseline", help="Save a regression baseline JSON snapshot.")
    base_cmd.add_argument("path", nargs="?", default=".", help="Path to repository root.")
    base_cmd.add_argument("--output", "-o", default=".repolens-baseline.json", help="Output file.")

    risk_cmd = sub.add_parser("risk", help="Rank files by Git churn x complexity.")
    risk_cmd.add_argument("path", nargs="?", default=".", help="Path to repository root.")
    risk_cmd.add_argument("--days", type=int, default=90, help="Lookback window in days.")
    risk_cmd.add_argument("--format", choices=_SUB_FORMATS, default="terminal", dest="fmt")
    risk_cmd.add_argument("--output", "-o", help="Write report to file.")

    clones_cmd = sub.add_parser("clones", help="Detect duplicated normalized code blocks.")
    clones_cmd.add_argument("path", nargs="?", default=".", help="Path to repository root.")
    clones_cmd.add_argument("--min-lines", type=int, default=8, help="Minimum block lines.")
    clones_cmd.add_argument("--format", choices=_SUB_FORMATS, default="terminal", dest="fmt")
    clones_cmd.add_argument("--output", "-o", help="Write report to file.")

    cycles_cmd = sub.add_parser("cycles", help="Detect circular imports and coupling metrics.")
    cycles_cmd.add_argument("path", nargs="?", default=".", help="Path to repository root.")
    cycles_cmd.add_argument("--fail-on-cycles", action="store_true", help="Exit 1 on cycles.")
    cycles_cmd.add_argument("--format", choices=_SUB_FORMATS, default="terminal", dest="fmt")
    cycles_cmd.add_argument("--output", "-o", help="Write report to file.")


def build_parser() -> argparse.ArgumentParser:
    """Create the top-level RepoLens argument parser."""
    parser = argparse.ArgumentParser(
        prog="repolens",
        description="Hybrid static analysis and multi-LLM codebase intelligence CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    scan_cmd = sub.add_parser("scan", help="Analyze a repository and print a report.")
    _add_report_flags(scan_cmd)
    scan_cmd.add_argument("--baseline", help="Compare results against a baseline JSON snapshot.")
    scan_cmd.add_argument("--no-regression", action="store_true", help="Fail on regressions.")
    scan_cmd.add_argument("--fail-on-cycles", action="store_true", help="Fail on import cycles.")

    diff_cmd = sub.add_parser("diff", help="Audit only files changed in Git working tree or PR.")
    _add_report_flags(diff_cmd)
    diff_cmd.add_argument("--base", default="HEAD", help="Base Git ref (e.g. origin/main).")
    diff_cmd.add_argument("--staged", action="store_true", help="Inspect only staged changes.")
    diff_cmd.add_argument("--max-complexity", type=int, default=None, help="Override max CC.")

    _add_analysis_subparsers(sub)

    arch_cmd = sub.add_parser("arch", help="Generate a Mermaid architecture graph.")
    arch_cmd.add_argument("path", nargs="?", default=".", help="Path to repository root.")
    arch_cmd.add_argument("--direction", choices=("LR", "TD"), default="LR")
    arch_cmd.add_argument("--max-nodes", type=int, default=40)
    arch_cmd.add_argument("--output", "-o")

    ai_cmd = sub.add_parser("ai", help="Run the grounded multi-LLM architect agent.")
    ai_cmd.add_argument("path", nargs="?", default=".")
    ai_cmd.add_argument(
        "--task",
        choices=("review", "onboard", "refactor", "readme"),
        default="review",
    )
    ai_cmd.add_argument(
        "--provider",
        choices=("auto", "openai", "anthropic", "gemini", "ollama"),
        default="auto",
    )
    ai_cmd.add_argument("--model")
    ai_cmd.add_argument("--dry-run", action="store_true")
    ai_cmd.add_argument("--output", "-o")

    badge_cmd = sub.add_parser("badge", help="Print a shields.io Markdown health badge.")
    badge_cmd.add_argument("path", nargs="?", default=".")

    sub.add_parser("version", help="Show RepoLens version.")
    return parser


def _handle_scan(args: argparse.Namespace) -> int:
    cfg = load_config(Path(args.path).resolve())
    result = scan_repository(args.path, top_hotspots=args.top, config=cfg)
    rendered = _render_result(result, args.output_format, args.no_color, args.output)
    _emit_output(rendered, args.output)

    failed = False
    if args.baseline:
        diff = compare_with_baseline(
            result, load_baseline(args.baseline), max_complexity=cfg.max_complexity
        )
        if args.output_format == "terminal":
            sys.stdout.write("\n" + format_baseline_diff(diff))
        if args.no_regression and diff.has_regressions:
            failed = True

    threshold = cfg.fail_under if args.fail_under is None else args.fail_under
    if args.fail_on_secrets and result.security_findings:
        failed = True
    if args.fail_on_cycles and result.coupling is not None and result.coupling.cycles:
        failed = True
    if threshold is not None and result.health.score < threshold:
        failed = True
    return 1 if failed else 0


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


def _handle_ai(args: argparse.Namespace) -> int:
    prompt = build_agent_context(scan_repository(args.path), task=args.task)
    if args.dry_run:
        output = (
            f"# RepoLens AI Dry Run (task={args.task}, "
            f"estimated_tokens={prompt.estimated_tokens})\n\n"
            f"## System Prompt\n{prompt.system}\n\n## User Prompt\n{prompt.user}\n"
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


def _dispatch_v2(args: argparse.Namespace) -> int | None:
    if args.command == "baseline":
        result = scan_repository(args.path, top_hotspots=50)
        save_baseline(result, args.output)
        _emit_output(f"Saved baseline to {args.output} (score={result.health.score})\n", None)
        return 0
    if args.command == "risk":
        res = scan_repository(args.path, top_hotspots=50, detect_clones=False)
        report = analyze_churn_risk(Path(args.path).resolve(), res.files, days=args.days)
        _emit_output(format_risk_report(report, fmt=args.fmt), args.output)
        return 0
    if args.command == "clones":
        res = scan_repository(args.path, detect_clones=False)
        clones = detect_duplicates(Path(args.path).resolve(), res.files, min_lines=args.min_lines)
        _emit_output(format_clones_report(clones, fmt=args.fmt), args.output)
        return 0
    if args.command == "cycles":
        res = scan_repository(args.path, detect_clones=False)
        coupling = analyze_coupling(res.dependencies, res.files)
        _emit_output(format_cycles_report(coupling, fmt=args.fmt), args.output)
        return 1 if args.fail_on_cycles and coupling.cycles else 0
    return None


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint returning a POSIX exit code."""
    _configure_stdio()
    args = build_parser().parse_args(argv)
    try:
        v2_code = _dispatch_v2(args)
        if v2_code is not None:
            return v2_code
        if args.command == "version":
            sys.stdout.write(f"repolens {VERSION}\n")
            return 0
        if args.command == "scan":
            return _handle_scan(args)
        if args.command == "diff":
            return _handle_diff(args)
        if args.command == "arch":
            res = scan_repository(args.path)
            mermaid = generate_mermaid(res, direction=args.direction, max_nodes=args.max_nodes)
            _emit_output(mermaid, args.output)
            return 0
        if args.command == "ai":
            return _handle_ai(args)
        if args.command == "badge":
            _emit_output(format_badge(scan_repository(args.path)) + "\n", None)
            return 0
    except (FileNotFoundError, NotADirectoryError, ValueError, RuntimeError) as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2
    return 0
