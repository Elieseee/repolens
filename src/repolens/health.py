"""Weighted 100-point repository engineering health scoring."""

from __future__ import annotations

from pathlib import Path

from repolens.models import FileMetrics, FunctionMetric, HealthCheck, HealthReport, SecurityFinding

_MANIFEST_NAMES = frozenset(
    {
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "requirements.txt",
        "package.json",
        "Cargo.toml",
        "go.mod",
        "pom.xml",
        "build.gradle",
        "build.gradle.kts",
        "Gemfile",
        "composer.json",
    }
)

_LICENSE_NAMES = frozenset({"license", "license.md", "license.txt", "copying"})

_CI_FILES = frozenset({".gitlab-ci.yml", "jenkinsfile", ".circleci/config.yml"})


def _is_test_file(rel_path: str) -> bool:
    posix = rel_path.replace("\\", "/").lower()
    parts = posix.split("/")
    name = parts[-1]
    if any(seg in ("test", "tests", "__tests__", "spec") for seg in parts[:-1]):
        return True
    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or name.endswith("_test.go")
        or ".test." in name
        or ".spec." in name
    )


def _score_to_grade(score: int) -> str:
    thresholds: tuple[tuple[int, str], ...] = (
        (95, "A+"),
        (90, "A"),
        (85, "A-"),
        (80, "B+"),
        (75, "B"),
        (70, "B-"),
        (60, "C"),
        (50, "D"),
    )
    for minimum, grade in thresholds:
        if score >= minimum:
            return grade
    return "F"


def _check_documentation(root: Path) -> tuple[HealthCheck, str | None]:
    readme = root / "README.md"
    if not readme.exists():
        readme = root / "readme.md"
    if not readme.is_file():
        check = HealthCheck("Documentation", "README.md", False, 0.0, 15.0, "Missing README.md")
        return check, "Add a comprehensive README.md at the repository root."
    length = len(readme.read_text(encoding="utf-8", errors="ignore").strip())
    if length >= 300:
        detail = f"README.md present ({length:,} chars)"
        return HealthCheck("Documentation", "README.md", True, 15.0, 15.0, detail), None
    detail = f"README.md is brief ({length} chars)"
    rec = "Expand README.md with architecture, installation, usage examples, and tests."
    return HealthCheck("Documentation", "README.md", False, 8.0, 15.0, detail), rec


def _check_licensing(basenames_lower: set[str]) -> tuple[HealthCheck, str | None]:
    has_license = any(name in _LICENSE_NAMES for name in basenames_lower)
    detail = "License file present" if has_license else "No LICENSE file found"
    check = HealthCheck(
        "Licensing", "LICENSE", has_license, 10.0 if has_license else 0.0, 10.0, detail
    )
    rec = None if has_license else "Add a LICENSE file (e.g., MIT or Apache-2.0)."
    return check, rec


def _check_testing(files: list[FileMetrics]) -> tuple[HealthCheck, str | None]:
    test_files = [f for f in files if _is_test_file(f.path)]
    if not test_files:
        check = HealthCheck("Testing", "Automated Tests", False, 0.0, 20.0, "No test files found")
        return check, "Add unit tests under tests/ to protect core behavior."
    test_loc = sum(f.code_lines for f in test_files)
    total_loc = max(1, sum(f.code_lines for f in files) - test_loc)
    ratio = test_loc / total_loc
    if ratio >= 0.2:
        detail = f"{len(test_files)} test files ({ratio:.0%} test-to-code ratio)"
        return HealthCheck("Testing", "Automated Tests", True, 20.0, 20.0, detail), None
    detail = f"{len(test_files)} test files ({ratio:.0%} ratio; target >= 20%)"
    rec = "Increase automated test coverage to at least a 20% ratio."
    return HealthCheck("Testing", "Automated Tests", True, 13.0, 20.0, detail), rec


def _check_ci(lower_paths: set[str]) -> tuple[HealthCheck, str | None]:
    has_ci = any(
        p.startswith(".github/workflows/") and (p.endswith(".yml") or p.endswith(".yaml"))
        for p in lower_paths
    ) or any(p in _CI_FILES for p in lower_paths)
    detail = "CI workflow configured" if has_ci else "No CI pipeline detected"
    check = HealthCheck(
        "CI/CD", "Workflow Automation", has_ci, 15.0 if has_ci else 0.0, 15.0, detail
    )
    rec = None if has_ci else "Add a GitHub Actions workflow under .github/workflows/ci.yml."
    return check, rec


def _check_hygiene(
    rel_paths: list[str], lower_paths: set[str]
) -> tuple[HealthCheck, list[str]]:
    has_gitignore = ".gitignore" in lower_paths
    has_manifest = any(Path(p).name in _MANIFEST_NAMES for p in rel_paths)
    score = (5.0 if has_gitignore else 0.0) + (5.0 if has_manifest else 0.0)
    parts = [
        ".gitignore present" if has_gitignore else "missing .gitignore",
        "manifest present" if has_manifest else "missing project manifest",
    ]
    recs: list[str] = []
    if not has_gitignore:
        recs.append("Add a .gitignore tailored to your language stack.")
    if not has_manifest:
        recs.append("Add a project manifest (pyproject.toml, package.json, etc.).")
    check = HealthCheck(
        "Repo Hygiene", "Config & Manifest", score == 10.0, score, 10.0, ", ".join(parts)
    )
    return check, recs


def _check_complexity(
    hotspots: list[FunctionMetric],
    max_complexity: int,
    max_function_lines: int,
) -> tuple[HealthCheck, str | None]:
    total = len(hotspots)
    if total == 0:
        msg = "No functions exceeding complexity thresholds"
        return HealthCheck("Code Complexity", "Maintainability", True, 15.0, 15.0, msg), None
    complex_fns = [
        fn
        for fn in hotspots
        if fn.cyclomatic_complexity > max_complexity or fn.line_count > max_function_lines
    ]
    ratio = len(complex_fns) / total
    score = max(0.0, 15.0 - min(15.0, round(ratio * 30.0, 1)))
    detail = (
        f"{len(complex_fns)}/{total} functions over "
        f"CC>{max_complexity} or >{max_function_lines} lines"
    )
    rec: str | None = None
    if complex_fns:
        top = complex_fns[0]
        rec = (
            f"Refactor hotspot `{top.name}` in {top.file_path}:{top.lineno} "
            f"(CC={top.cyclomatic_complexity}, {top.line_count} lines)."
        )
    check = HealthCheck("Code Complexity", "Maintainability", score >= 12.0, score, 15.0, detail)
    return check, rec


def _check_security(findings: list[SecurityFinding]) -> tuple[HealthCheck, str | None]:
    penalties = {"CRITICAL": 15.0, "HIGH": 8.0, "MEDIUM": 3.0}
    penalty = sum(penalties.get(f.severity, 0.0) for f in findings)
    score = max(0.0, 15.0 - penalty)
    detail = "0 findings detected" if not findings else f"{len(findings)} finding(s) detected"
    rec = (
        f"Resolve {len(findings)} security finding(s) reported by RepoLens." if findings else None
    )
    check = HealthCheck("Security Posture", "Secrets & Sinks", not findings, score, 15.0, detail)
    return check, rec


def evaluate_health(
    root: Path,
    files: list[FileMetrics],
    hotspots: list[FunctionMetric],
    security_findings: list[SecurityFinding],
    max_complexity: int = 15,
    max_function_lines: int = 80,
) -> HealthReport:
    """Evaluate 7 engineering dimensions totaling 100 points."""
    rel_paths = [f.path.replace("\\", "/") for f in files]
    lower_paths = {p.lower() for p in rel_paths}
    basenames_lower = {Path(p).name.lower() for p in rel_paths}

    checks: list[HealthCheck] = []
    recommendations: list[str] = []

    single_results = (
        _check_documentation(root),
        _check_licensing(basenames_lower),
        _check_testing(files),
        _check_ci(lower_paths),
    )
    for check, rec in single_results:
        checks.append(check)
        if rec:
            recommendations.append(rec)

    hygiene_check, hygiene_recs = _check_hygiene(rel_paths, lower_paths)
    checks.append(hygiene_check)
    recommendations.extend(hygiene_recs)

    for check, rec in (
        _check_complexity(hotspots, max_complexity, max_function_lines),
        _check_security(security_findings),
    ):
        checks.append(check)
        if rec:
            recommendations.append(rec)

    total_score = max(0, min(100, int(round(sum(c.score for c in checks)))))
    return HealthReport(
        score=total_score,
        grade=_score_to_grade(total_score),
        checks=tuple(checks),
        recommendations=tuple(recommendations),
    )
