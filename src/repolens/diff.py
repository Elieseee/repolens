"""Git diff scoping for auditing only files changed in a branch or PR."""

from __future__ import annotations

import subprocess
from pathlib import Path

from repolens.config import RepoLensConfig, load_config
from repolens.models import ScanResult
from repolens.scanner import scan_repository


def _run_git(root: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        check=False,
    )


def _parse_lines(stdout: str) -> list[str]:
    return [line.strip().replace("\\", "/") for line in stdout.splitlines() if line.strip()]


def get_changed_files(root: Path, base_ref: str = "HEAD", staged: bool = False) -> list[str]:
    """Return sorted relative POSIX paths changed compared to base_ref or staged."""
    probe = _run_git(root, ["rev-parse", "--is-inside-work-tree"])
    if probe.returncode != 0:
        raise RuntimeError(f"Not inside a Git repository: {root}")

    paths: set[str] = set()
    if staged:
        res = _run_git(root, ["diff", "--cached", "--name-only", "--diff-filter=ACMR"])
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or "Failed to inspect staged Git changes.")
        paths.update(_parse_lines(res.stdout))
    elif base_ref != "HEAD":
        res = _run_git(root, ["diff", "--name-only", "--diff-filter=ACMR", f"{base_ref}...HEAD"])
        if res.returncode != 0:
            res = _run_git(root, ["diff", "--name-only", "--diff-filter=ACMR", base_ref])
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or f"Failed to diff against '{base_ref}'.")
        paths.update(_parse_lines(res.stdout))
    else:
        mod = _run_git(root, ["diff", "--name-only", "--diff-filter=ACMR", "HEAD"])
        if mod.returncode == 0:
            paths.update(_parse_lines(mod.stdout))
        untracked = _run_git(root, ["ls-files", "--others", "--exclude-standard"])
        if untracked.returncode == 0:
            paths.update(_parse_lines(untracked.stdout))

    return sorted(paths)


def scan_diff(
    root_path: str | Path,
    base_ref: str = "HEAD",
    staged: bool = False,
    top_hotspots: int = 10,
    config: RepoLensConfig | None = None,
) -> ScanResult:
    """Analyze only files changed in the working tree, index, or relative to base_ref."""
    root = Path(root_path).resolve()
    changed = get_changed_files(root, base_ref=base_ref, staged=staged)
    active_cfg = load_config(root) if config is None else config
    return scan_repository(
        root,
        top_hotspots=top_hotspots,
        config=active_cfg,
        only_files=set(changed),
    )
