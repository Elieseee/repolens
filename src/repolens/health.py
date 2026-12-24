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
    if score >= 95:
        return "A+"
    if score >= 90:
        return "A"
    if score >= 85:
        return "A-"
    if score >= 80:
        return "B+"
    if score >= 75:
        return "B"
    if score >= 70:
        return "B-"
    if score >= 60:
        return "C"
    if score >= 50:
        return "D"
    return "F"


def evaluate_health(
    root: Path,
    files: list[FileMetrics],
    hotspots: list[FunctionMetric],
    security_findings: list[SecurityFinding],
) -> HealthReport:
    """Evaluate 7 engineering dimensions totaling 100 points."""
    checks: list[HealthCheck] = []
    recommendations: list[str] = []

    rel_paths = [f.path.replace("\\", "/") for f in files]
    lower_paths = {p.lower() for p in rel_paths}
    basenames_lower = {Path(p).name.lower() for p in rel_paths}

    # 1. Documentation (15 pts)
    readme_file = root / "README.md"
    if not readme_file.exists():
        readme_file = root / "readme.md"
    if readme_file.is_file():
        readme_len = len(readme_file.read_text(encoding="utf-8", errors="ignore").strip())
        if readme_len >= 300:
            checks.append(
                HealthCheck(
                    category="Documentation",
                    name="README.md",
                    passed=True,
                    score=15.0,
                    max_score=15.0,
                    detail=f"README.md present ({readme_len:,} chars)",
                )
            )
        else:
            checks.append(
                HealthCheck(
                    category="Documentation",
                    name="README.md",
                    passed=False,
                    score=8.0,
                    max_score=15.0,
                    detail=f"README.md is brief ({readme_len} chars)",
                )
            )
            recommendations.append(
                "Expand README.md with architecture, installation, usage examples, and tests."
            )
    else:
        checks.append(
            HealthCheck(
                category="Documentation",
                name="README.md",
                passed=False,
                score=0.0,
                max_score=15.0,
                detail="Missing README.md",
            )
        )
        recommendations.append("Add a comprehensive README.md at the repository root.")

    # 2. Licensing (10 pts)
    has_license = any(name in _LICENSE_NAMES for name in basenames_lower)
    checks.append(
        HealthCheck(
            category="Licensing",
            name="LICENSE",
            passed=has_license,
            score=10.0 if has_license else 0.0,
            max_score=10.0,
            detail="License file present" if has_license else "No LICENSE file found",
        )
    )
    if not has_license:
        recommendations.append("Add a LICENSE file (e.g., MIT or Apache-2.0).")

    # 3. Testing (20 pts)
    test_files = [f for f in files if _is_test_file(f.path)]
    test_loc = sum(f.code_lines for f in test_files)
    total_loc = max(1, sum(f.code_lines for f in files) - test_loc)
    ratio = test_loc / total_loc if test_files else 0.0
    if test_files and ratio >= 0.2:
        test_score = 20.0
        test_passed = True
        test_detail = f"{len(test_files)} test files ({ratio:.0%} test-to-code ratio)"
    elif test_files:
        test_score = 13.0
        test_passed = True
        test_detail = f"{len(test_files)} test files ({ratio:.0%} ratio; target >= 20%)"
        recommendations.append("Increase automated test coverage to at least a 20% ratio.")
    else:
        test_score = 0.0
        test_passed = False
        test_detail = "No automated test files detected"
        recommendations.append("Add unit tests under tests/ to protect core behavior.")
    checks.append(
        HealthCheck(
            category="Testing",
            name="Automated Tests",
            passed=test_passed,
            score=test_score,
            max_score=20.0,
            detail=test_detail,
        )
    )

    # 4. CI/CD Automation (15 pts)
    has_ci = any(
        p.startswith(".github/workflows/") and (p.endswith(".yml") or p.endswith(".yaml"))
        for p in lower_paths
    ) or any(p in _CI_FILES for p in lower_paths)
    checks.append(
        HealthCheck(
            category="CI/CD",
            name="Workflow Automation",
            passed=has_ci,
            score=15.0 if has_ci else 0.0,
            max_score=15.0,
            detail="CI workflow configured" if has_ci else "No CI pipeline detected",
        )
    )
    if not has_ci:
        recommendations.append("Add a GitHub Actions workflow under .github/workflows/ci.yml.")

    # 5. Repository Hygiene (10 pts)
    has_gitignore = ".gitignore" in lower_paths
    has_manifest = any(Path(p).name in _MANIFEST_NAMES for p in rel_paths)
    hygiene_score = (5.0 if has_gitignore else 0.0) + (5.0 if has_manifest else 0.0)
    hygiene_parts = []
    hygiene_parts.append(".gitignore present" if has_gitignore else "missing .gitignore")
    hygiene_parts.append("manifest present" if has_manifest else "missing project manifest")
    checks.append(
        HealthCheck(
            category="Repo Hygiene",
            name="Config & Manifest",
            passed=hygiene_score == 10.0,
            score=hygiene_score,
            max_score=10.0,
            detail=", ".join(hygiene_parts),
        )
    )
    if not has_gitignore:
        recommendations.append("Add a .gitignore tailored to your language stack.")
    if not has_manifest:
        recommendations.append("Add a project manifest (pyproject.toml, package.json, etc.).")

    # 6. Code Complexity (15 pts)
    total_functions = len(hotspots)
    complex_functions = [
        fn for fn in hotspots if fn.cyclomatic_complexity > 15 or fn.line_count > 80
    ]
    if total_functions == 0:
        complexity_score = 15.0
        complexity_detail = "No functions exceeding complexity thresholds"
    else:
        hotspot_ratio = len(complex_functions) / total_functions
        penalty = min(15.0, round(hotspot_ratio * 30.0, 1))
        complexity_score = max(0.0, 15.0 - penalty)
        complexity_detail = (
            f"{len(complex_functions)}/{total_functions} functions over CC>15 or >80 lines"
        )
    checks.append(
        HealthCheck(
            category="Code Complexity",
            name="Maintainability",
            passed=complexity_score >= 12.0,
            score=complexity_score,
            max_score=15.0,
            detail=complexity_detail,
        )
    )
    if complex_functions:
        top = complex_functions[0]
        recommendations.append(
            f"Refactor hotspot `{top.name}` in {top.file_path}:{top.lineno} "
            f"(CC={top.cyclomatic_complexity}, {top.line_count} lines)."
        )

    # 7. Security Posture (15 pts)
    sec_penalty = 0.0
    for finding in security_findings:
        if finding.severity == "CRITICAL":
            sec_penalty += 15.0
        elif finding.severity == "HIGH":
            sec_penalty += 8.0
        elif finding.severity == "MEDIUM":
            sec_penalty += 3.0
    sec_score = max(0.0, 15.0 - sec_penalty)
    sec_detail = (
        "0 findings detected"
        if not security_findings
        else f"{len(security_findings)} finding(s) detected"
    )
    checks.append(
        HealthCheck(
            category="Security Posture",
            name="Secrets & Sinks",
            passed=len(security_findings) == 0,
            score=sec_score,
            max_score=15.0,
            detail=sec_detail,
        )
    )
    if security_findings:
        recommendations.append(
            f"Resolve {len(security_findings)} security finding(s) reported by RepoLens."
        )

    total_score = int(round(sum(check.score for check in checks)))
    total_score = max(0, min(100, total_score))
    return HealthReport(
        score=total_score,
        grade=_score_to_grade(total_score),
        checks=tuple(checks),
        recommendations=tuple(recommendations),
    )
