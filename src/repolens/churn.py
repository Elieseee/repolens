"""Git churn x complexity risk matrix analyzer."""

from __future__ import annotations

import subprocess
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

from repolens.models import FileMetrics, RiskFile, RiskReport


def _parse_numstat(output: str) -> tuple[dict[str, int], dict[str, int]]:
    """Parse git log --numstat output into (commit_counts, lines_changed)."""
    commits: dict[str, int] = defaultdict(int)
    churn: dict[str, int] = defaultdict(int)
    seen_in_commit: set[str] = set()

    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line == "COMMIT":
            seen_in_commit.clear()
            continue
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        added_raw, deleted_raw, path_raw = parts
        rel = path_raw.replace("\\", "/")
        if rel not in seen_in_commit:
            commits[rel] += 1
            seen_in_commit.add(rel)
        if added_raw.isdigit() and deleted_raw.isdigit():
            churn[rel] += int(added_raw) + int(deleted_raw)

    return commits, churn


def analyze_churn_risk(
    root: Path,
    files: Sequence[FileMetrics],
    days: int = 90,
    limit: int = 15,
) -> RiskReport:
    """Rank files by Git churn multiplied by cyclomatic complexity."""
    cmd = [
        "git",
        "-C",
        str(root),
        "log",
        "--numstat",
        "--format=tformat:COMMIT",
        f"--since={max(1, days)}.days.ago",
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return RiskReport(days=days, files=(), git_available=False)

    if proc.returncode != 0:
        return RiskReport(days=days, files=(), git_available=False)

    commits, churn = _parse_numstat(proc.stdout)
    risk_files: list[RiskFile] = []

    for file in files:
        count = commits.get(file.path, 0)
        if count == 0:
            continue
        lines_changed = churn.get(file.path, 0)
        ccs = [fn.cyclomatic_complexity for fn in file.functions]
        max_cc = max(ccs, default=1)
        avg_cc = (sum(ccs) / len(ccs)) if ccs else 1.0
        score = count * (1.0 + max_cc / 5.0) + lines_changed / 100.0
        risk_files.append(
            RiskFile(
                path=file.path,
                commits=count,
                lines_changed=lines_changed,
                max_cc=max_cc,
                avg_cc=round(avg_cc, 2),
                risk_score=round(score, 2),
            )
        )

    risk_files.sort(key=lambda r: (-r.risk_score, -r.commits, r.path))
    return RiskReport(days=days, files=tuple(risk_files[: max(1, limit)]), git_available=True)
