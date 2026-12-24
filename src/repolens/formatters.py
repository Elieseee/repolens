"""Terminal, JSON, Markdown, SARIF 2.1.0, and shields.io badge formatters."""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import quote

from repolens import __version__
from repolens.models import (
    BaselineDiff,
    CouplingReport,
    DuplicationReport,
    RiskReport,
    ScanResult,
)
from repolens.security import get_rule_catalog

_RESET = "\033[0m"
_BOLD = "\033[1m"
_GREEN = "\033[32m"
_YELLOW = "\033[33m"
_RED = "\033[31m"
_CYAN = "\033[36m"
_DIM = "\033[2m"


def _use_color(requested: bool) -> bool:
    if not requested:
        return False
    return os.environ.get("NO_COLOR", "") == ""


def _style(text: str, code: str, enabled: bool) -> str:
    if not enabled:
        return text
    return f"{code}{text}{_RESET}"


def _progress_bar(percentage: float, width: int = 16) -> str:
    filled = int(round((max(0.0, min(100.0, percentage)) / 100.0) * width))
    return "#" * filled + "-" * (width - filled)


def _score_color(score: int) -> str:
    if score >= 85:
        return _GREEN
    if score >= 65:
        return _YELLOW
    return _RED


def _format_metrics_line(result: ScanResult) -> str | None:
    parts: list[str] = []
    if result.coupling is not None:
        parts.append(f"Cycles: {len(result.coupling.cycles)}")
    if result.duplication is not None:
        parts.append(f"Duplication: {result.duplication.duplication_pct:.1f}%")
    return "Metrics:    " + " | ".join(parts) if parts else None


def _format_security_section(result: ScanResult, color: bool) -> list[str]:
    lines = ["", _style("Security Findings", _BOLD, color)]
    if not result.security_findings:
        lines.append("  " + _style("[PASS] 0 secrets or dangerous sinks detected.", _GREEN, color))
        return lines
    for finding in result.security_findings:
        sev_color = _RED if finding.severity in ("CRITICAL", "HIGH") else _YELLOW
        sev_badge = _style(f"[{finding.severity}]", sev_color, color)
        lines.append(
            f"  {sev_badge} {finding.rule_id} {finding.title} "
            f"({finding.file_path}:{finding.line})"
        )
        lines.append("    " + _style(finding.snippet, _DIM, color))
    return lines


def format_terminal(result: ScanResult, color: bool = True) -> str:
    """Format an executive repository report suitable for any terminal."""
    c = _use_color(color)
    out: list[str] = []
    title = f"RepoLens v{__version__} -- Repository Intelligence Report"
    out.append(_style(title, _BOLD + _CYAN, c))
    out.append("=" * len(title))

    score_text = f"{result.health.score}/100  (Grade: {result.health.grade})"
    out.append(f"Root:       {result.root}")
    out.append(f"Score:      {_style(score_text, _BOLD + _score_color(result.health.score), c)}")
    out.append(
        f"Files:      {result.total_files:,} | Code: {result.total_code_lines:,} | "
        f"Comments: {result.total_comment_lines:,} | Blank: {result.total_blank_lines:,}"
    )
    metrics_line = _format_metrics_line(result)
    if metrics_line is not None:
        out.append(metrics_line)

    out.extend(["", _style("Languages", _BOLD, c)])
    for lang in result.languages[:8]:
        bar = _progress_bar(lang.percentage)
        out.append(
            f"  {lang.language:<14} [{bar}] {lang.percentage:5.1f}%  "
            f"({lang.files} files, {lang.code_lines:,} LOC)"
        )

    out.extend(["", _style("Health Checks", _BOLD, c)])
    for check in result.health.checks:
        if check.passed and check.score >= check.max_score:
            badge = _style("[PASS]", _GREEN, c)
        else:
            label = "[WARN]" if check.score > 0 else "[FAIL]"
            tone = _YELLOW if check.score > 0 else _RED
            badge = _style(label, tone, c)
        out.append(
            f"  {badge} {check.category:<18} {check.score:4.1f}/{check.max_score:<4.0f} "
            f"{check.detail}"
        )

    if result.hotspots:
        out.extend(["", _style("Top Complexity Hotspots", _BOLD, c)])
        for fn in result.hotspots[:8]:
            cc_label = f"CC={fn.cyclomatic_complexity:<2}"
            cc_styled = _style(cc_label, _RED if fn.cyclomatic_complexity > 15 else _CYAN, c)
            out.append(
                f"  {cc_styled} | {fn.line_count:>3} lines | "
                f"{fn.file_path}:{fn.lineno} -> {fn.name}"
            )

    out.extend(_format_security_section(result, c))
    if result.health.recommendations:
        out.extend(["", _style("Recommendations", _BOLD, c)])
        out.extend(f"  - {rec}" for rec in result.health.recommendations)

    return "\n".join(out) + "\n"


def format_json(result: ScanResult) -> str:
    """Serialize the full ScanResult as indented JSON."""
    return json.dumps(result.to_dict(), indent=2) + "\n"


def format_markdown(result: ScanResult) -> str:
    """Format the repository report as GitHub-flavored Markdown."""
    lines: list[str] = [
        "# RepoLens Audit Report",
        "",
        f"- **Score:** `{result.health.score}/100` (Grade: **`{result.health.grade}`**)",
        f"- **Files:** `{result.total_files:,}`",
        (
            f"- **Lines:** `{result.total_code_lines:,}` code / "
            f"`{result.total_comment_lines:,}` comments / `{result.total_blank_lines:,}` blank"
        ),
        "",
        "## Health Checks",
        "",
        "| Status | Category | Score | Detail |",
        "|---|---|---:|---|",
    ]

    for check in result.health.checks:
        status = "PASS" if check.passed and check.score >= check.max_score else "WARN"
        if check.score == 0:
            status = "FAIL"
        lines.append(
            f"| {status} | {check.category} | {check.score:.1f}/{check.max_score:.0f} | "
            f"{check.detail} |"
        )

    lines.extend(["", "## Languages", "", "| Language | Files | Code LOC | Share |"])
    lines.append("|---|---:|---:|---:|")
    for lang in result.languages[:10]:
        lines.append(
            f"| {lang.language} | {lang.files} | {lang.code_lines:,} | {lang.percentage:.1f}% |"
        )

    if result.hotspots:
        lines.extend(
            [
                "",
                "## Top Complexity Hotspots",
                "",
                "| Function | Location | Complexity | Lines | Nesting |",
                "|---|---|---:|---:|---:|",
            ]
        )
        for fn in result.hotspots[:10]:
            lines.append(
                f"| `{fn.name}` | `{fn.file_path}:{fn.lineno}` | "
                f"{fn.cyclomatic_complexity} | {fn.line_count} | {fn.max_nesting} |"
            )

    lines.extend(["", "## Security Findings", ""])
    if not result.security_findings:
        lines.append("No secrets or dangerous code sinks detected.")
    else:
        lines.append("| Severity | Rule | Location | Title |")
        lines.append("|---|---|---|---|")
        for finding in result.security_findings:
            lines.append(
                f"| {finding.severity} | `{finding.rule_id}` | "
                f"`{finding.file_path}:{finding.line}` | {finding.title} |"
            )

    if result.health.recommendations:
        lines.extend(["", "## Recommendations", ""])
        for rec in result.health.recommendations:
            lines.append(f"- {rec}")

    return "\n".join(lines) + "\n"


def _sarif_level(severity: str) -> str:
    if severity in ("CRITICAL", "HIGH"):
        return "error"
    if severity == "MEDIUM":
        return "warning"
    return "note"


def format_sarif(result: ScanResult) -> str:
    """Export security findings as valid SARIF 2.1.0 JSON for GitHub Code Scanning."""
    catalog = get_rule_catalog()
    rules: list[dict[str, Any]] = [
        {
            "id": rule_id,
            "name": title.replace(" ", ""),
            "shortDescription": {"text": title},
            "defaultConfiguration": {"level": _sarif_level(severity)},
        }
        for rule_id, (title, severity) in sorted(catalog.items())
    ]

    sarif_results: list[dict[str, Any]] = []
    for finding in result.security_findings:
        uri = finding.file_path.replace("\\", "/")
        sarif_results.append(
            {
                "ruleId": finding.rule_id,
                "level": _sarif_level(finding.severity),
                "message": {"text": f"{finding.title}: {finding.recommendation}"},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": uri},
                            "region": {"startLine": max(1, finding.line)},
                        }
                    }
                ],
            }
        )

    payload: dict[str, Any] = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "RepoLens",
                        "version": __version__,
                        "informationUri": "https://github.com/Elieseee/repolens",
                        "rules": rules,
                    }
                },
                "results": sarif_results,
            }
        ],
    }
    return json.dumps(payload, indent=2) + "\n"


def format_badge(result: ScanResult) -> str:
    """Generate a shields.io Markdown badge reflecting score and grade."""
    score = result.health.score
    if score >= 95:
        color = "brightgreen"
    elif score >= 85:
        color = "green"
    elif score >= 75:
        color = "yellowgreen"
    elif score >= 65:
        color = "yellow"
    elif score >= 50:
        color = "orange"
    else:
        color = "red"

    label = quote("repolens")
    message = quote(f"{score}/100 ({result.health.grade})")
    return f"![RepoLens Health](https://img.shields.io/badge/{label}-{message}-{color})"


def format_baseline_diff(diff: BaselineDiff) -> str:
    """Format baseline regression comparison for terminal output."""
    sign = "+" if diff.score_delta >= 0 else ""
    lines = [
        f"Baseline Score: {diff.baseline_score} -> {diff.current_score} "
        f"({sign}{diff.score_delta})",
        f"Findings:       +{len(diff.new_findings)} new, -{diff.resolved_findings} resolved",
        f"Hotspots:       +{len(diff.new_hotspots)} new/worse, -{diff.resolved_hotspots} resolved",
    ]
    for finding in diff.new_findings:
        lines.append(
            f"  [NEW {finding.severity}] {finding.rule_id} "
            f"{finding.file_path}:{finding.line} - {finding.title}"
        )
    for fn in diff.new_hotspots:
        lines.append(
            f"  [HOTSPOT] {fn.file_path}:{fn.lineno} {fn.name} (CC={fn.cyclomatic_complexity})"
        )
    status = "REGRESSION DETECTED" if diff.has_regressions else "PASS (no regressions)"
    lines.append(f"Status:         {status}")
    return "\n".join(lines) + "\n"


def format_risk_report(report: RiskReport, fmt: str = "terminal") -> str:
    """Format Git churn x complexity risk matrix."""
    if fmt == "json":
        return json.dumps(report.to_dict(), indent=2) + "\n"
    if not report.git_available:
        return "Git history unavailable for churn risk analysis.\n"
    if fmt == "markdown":
        lines = [
            f"# Risk Matrix (Last {report.days} Days)",
            "",
            "| Risk | Commits | Churn | Max CC | File |",
            "|---:|---:|---:|---:|---|",
        ]
        for r in report.files:
            lines.append(
                f"| {r.risk_score:.1f} | {r.commits} | {r.lines_changed} | "
                f"{r.max_cc} | `{r.path}` |"
            )
        return "\n".join(lines) + "\n"
    lines = [f"RepoLens Risk Matrix (last {report.days} days)"]
    lines.append("-" * 64)
    if not report.files:
        lines.append("No Git churn recorded in the requested window.")
    for r in report.files:
        lines.append(
            f"  risk={r.risk_score:6.1f} | commits={r.commits:>3} | "
            f"churn={r.lines_changed:>4} | maxCC={r.max_cc:>2} | {r.path}"
        )
    return "\n".join(lines) + "\n"


def format_clones_report(report: DuplicationReport, fmt: str = "terminal") -> str:
    """Format code duplication report."""
    if fmt == "json":
        return json.dumps(report.to_dict(), indent=2) + "\n"
    if fmt == "markdown":
        lines = [
            "# Code Duplication Report",
            "",
            f"- **Duplication:** `{report.duplication_pct:.2f}%` "
            f"({report.duplicated_lines} lines across {len(report.blocks)} block(s))",
        ]
        for b in report.blocks:
            lines.append(
                f"- `{b.file_a}:{b.line_a}` <-> `{b.file_b}:{b.line_b}` ({b.line_count} lines)"
            )
        return "\n".join(lines) + "\n"
    lines = [
        f"Code Duplication: {report.duplication_pct:.2f}% "
        f"({report.duplicated_lines} lines, {len(report.blocks)} block(s))"
    ]
    for b in report.blocks:
        lines.append(f"  {b.line_count:>3} lines | {b.file_a}:{b.line_a} <-> {b.file_b}:{b.line_b}")
    return "\n".join(lines) + "\n"


def format_cycles_report(report: CouplingReport, fmt: str = "terminal") -> str:
    """Format circular dependency and module coupling report."""
    if fmt == "json":
        return json.dumps(report.to_dict(), indent=2) + "\n"
    if fmt == "markdown":
        lines = [
            "# Coupling & Circular Dependencies",
            "",
            f"- **Cycles:** `{len(report.cycles)}`",
            f"- **Max Fan-In / Fan-Out:** `{report.max_fan_in}` / `{report.max_fan_out}`",
        ]
        for cycle in report.cycles:
            lines.append("- " + " -> ".join(f"`{c}`" for c in (*cycle, cycle[0])))
        return "\n".join(lines) + "\n"
    lines = [
        f"Coupling Report: {len(report.cycles)} cycle(s) | "
        f"max fan-in={report.max_fan_in}, max fan-out={report.max_fan_out}"
    ]
    for cycle in report.cycles:
        lines.append("  [CYCLE] " + " -> ".join((*cycle, cycle[0])))
    for mod in report.modules[:10]:
        lines.append(
            f"  in={mod.fan_in:>2} out={mod.fan_out:>2} I={mod.instability:.2f} | {mod.path}"
        )
    return "\n".join(lines) + "\n"
