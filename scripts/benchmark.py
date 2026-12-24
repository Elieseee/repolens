"""Reproducible RepoLens v2.0.0 performance benchmark."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from repolens.coupling import analyze_coupling  # noqa: E402
from repolens.duplication import detect_duplicates  # noqa: E402
from repolens.formatters import format_sarif  # noqa: E402
from repolens.html_report import format_html  # noqa: E402
from repolens.scanner import scan_repository  # noqa: E402


def bench_repo(target: Path) -> dict[str, object]:
    t0 = time.perf_counter()
    res = scan_repository(target, detect_clones=False)
    scan_ms = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    coupling = analyze_coupling(res.dependencies, res.files)
    coupling_ms = (time.perf_counter() - t1) * 1000.0

    t2 = time.perf_counter()
    dupes = detect_duplicates(target, res.files)
    dupes_ms = (time.perf_counter() - t2) * 1000.0

    t3 = time.perf_counter()
    format_html(res)
    html_ms = (time.perf_counter() - t3) * 1000.0

    t4 = time.perf_counter()
    format_sarif(res)
    sarif_ms = (time.perf_counter() - t4) * 1000.0

    total_ms = scan_ms + coupling_ms + dupes_ms + html_ms + sarif_ms
    return {
        "repo": target.name,
        "files": res.total_files,
        "code_lines": res.total_code_lines,
        "score": res.health.score,
        "grade": res.health.grade,
        "cycles": len(coupling.cycles),
        "duplication_pct": dupes.duplication_pct,
        "scan_ms": round(scan_ms, 2),
        "coupling_ms": round(coupling_ms, 2),
        "duplication_ms": round(dupes_ms, 2),
        "html_ms": round(html_ms, 2),
        "sarif_ms": round(sarif_ms, 2),
        "total_ms": round(total_ms, 2),
        "loc_per_sec": round((res.total_code_lines / max(0.001, scan_ms / 1000.0))),
    }


def main() -> None:
    targets = [ROOT]
    sibling = ROOT.parent / "sentinel-ops"
    if sibling.is_dir():
        targets.append(sibling)
    results = [bench_repo(t) for t in targets]
    print(json.dumps({"python": sys.version.split()[0], "results": results}, indent=2))


if __name__ == "__main__":
    main()
