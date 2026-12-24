"""Baseline snapshot creation and regression gating."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from repolens.models import BaselineDiff, FunctionMetric, ScanResult, SecurityFinding


def fingerprint_finding(finding: SecurityFinding) -> str:
    """Create a stable redacted fingerprint for a security finding."""
    raw = f"{finding.rule_id}|{finding.file_path}|{finding.snippet}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _hotspot_key(fn: FunctionMetric) -> str:
    return f"{fn.file_path}::{fn.name}"


def create_baseline(result: ScanResult) -> dict[str, Any]:
    """Serialize a regression baseline dictionary from a ScanResult."""
    fingerprints = sorted({fingerprint_finding(f) for f in result.security_findings})
    hotspot_map = {
        _hotspot_key(fn): fn.cyclomatic_complexity
        for fn in result.hotspots
        if fn.cyclomatic_complexity > 0
    }
    return {
        "version": 1,
        "score": result.health.score,
        "grade": result.health.grade,
        "finding_fingerprints": fingerprints,
        "hotspot_map": hotspot_map,
    }


def save_baseline(result: ScanResult, path: str | Path) -> None:
    """Write a baseline JSON snapshot to disk."""
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(create_baseline(result), indent=2) + "\n", encoding="utf-8")


def load_baseline(path: str | Path) -> dict[str, Any]:
    """Read and validate a baseline JSON snapshot."""
    src = Path(path)
    if not src.is_file():
        raise FileNotFoundError(f"Baseline file not found: {src}")
    data = json.loads(src.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "score" not in data:
        raise ValueError(f"Invalid baseline file: {src}")
    return data


def compare_with_baseline(
    result: ScanResult,
    baseline: Mapping[str, Any],
    max_complexity: int = 15,
) -> BaselineDiff:
    """Compare current scan against a baseline to detect regressions."""
    baseline_score = int(baseline.get("score", 0))
    known_fps = {str(fp) for fp in baseline.get("finding_fingerprints", [])}
    raw_map = baseline.get("hotspot_map", {})
    known_hotspots: dict[str, int] = (
        {str(k): int(v) for k, v in raw_map.items()} if isinstance(raw_map, Mapping) else {}
    )

    current_fps = {fingerprint_finding(f) for f in result.security_findings}
    new_findings = tuple(
        f for f in result.security_findings if fingerprint_finding(f) not in known_fps
    )
    resolved_findings = len(known_fps - current_fps)

    current_keys: set[str] = set()
    new_hotspots: list[FunctionMetric] = []
    for fn in result.hotspots:
        key = _hotspot_key(fn)
        current_keys.add(key)
        prev_cc = known_hotspots.get(key)
        if fn.cyclomatic_complexity > max_complexity and (
            prev_cc is None or fn.cyclomatic_complexity > prev_cc
        ):
            new_hotspots.append(fn)

    resolved_hotspots = sum(
        1
        for key, prev_cc in known_hotspots.items()
        if prev_cc > max_complexity and key not in current_keys
    )

    return BaselineDiff(
        baseline_score=baseline_score,
        current_score=result.health.score,
        score_delta=result.health.score - baseline_score,
        new_findings=new_findings,
        resolved_findings=resolved_findings,
        new_hotspots=tuple(new_hotspots),
        resolved_hotspots=resolved_hotspots,
    )
