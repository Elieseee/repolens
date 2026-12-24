"""Immutable, strictly typed data models for RepoLens analysis results."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class FunctionMetric:
    """Complexity and size metrics for a single function or method."""

    name: str
    file_path: str
    lineno: int
    end_lineno: int
    line_count: int
    cyclomatic_complexity: int
    max_nesting: int
    arg_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "file_path": self.file_path,
            "lineno": self.lineno,
            "end_lineno": self.end_lineno,
            "line_count": self.line_count,
            "cyclomatic_complexity": self.cyclomatic_complexity,
            "max_nesting": self.max_nesting,
            "arg_count": self.arg_count,
        }


@dataclass(frozen=True)
class FileMetrics:
    """Line counts, structural metrics, and imports for a source file."""

    path: str
    language: str
    total_lines: int
    code_lines: int
    comment_lines: int
    blank_lines: int
    size_bytes: int
    functions: tuple[FunctionMetric, ...] = ()
    class_count: int = 0
    imports: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "language": self.language,
            "total_lines": self.total_lines,
            "code_lines": self.code_lines,
            "comment_lines": self.comment_lines,
            "blank_lines": self.blank_lines,
            "size_bytes": self.size_bytes,
            "functions": [fn.to_dict() for fn in self.functions],
            "class_count": self.class_count,
            "imports": list(self.imports),
        }


@dataclass(frozen=True)
class SecurityFinding:
    """A redacted secret exposure or dangerous code sink finding."""

    rule_id: str
    title: str
    severity: str
    file_path: str
    line: int
    snippet: str
    recommendation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "title": self.title,
            "severity": self.severity,
            "file_path": self.file_path,
            "line": self.line,
            "snippet": self.snippet,
            "recommendation": self.recommendation,
        }


@dataclass(frozen=True)
class HealthCheck:
    """Score breakdown for a single repository health dimension."""

    category: str
    name: str
    passed: bool
    score: float
    max_score: float
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "name": self.name,
            "passed": self.passed,
            "score": round(self.score, 2),
            "max_score": round(self.max_score, 2),
            "detail": self.detail,
        }


@dataclass(frozen=True)
class HealthReport:
    """Aggregate 100-point engineering health score and recommendations."""

    score: int
    grade: str
    checks: tuple[HealthCheck, ...]
    recommendations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "grade": self.grade,
            "checks": [check.to_dict() for check in self.checks],
            "recommendations": list(self.recommendations),
        }


@dataclass(frozen=True)
class DependencyEdge:
    """Directed internal import edge between two repository files."""

    source: str
    target: str

    def to_dict(self) -> dict[str, str]:
        return {"source": self.source, "target": self.target}


@dataclass(frozen=True)
class LanguageSummary:
    """Aggregated file and line counts for a detected language."""

    language: str
    files: int
    code_lines: int
    comment_lines: int
    blank_lines: int
    percentage: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "language": self.language,
            "files": self.files,
            "code_lines": self.code_lines,
            "comment_lines": self.comment_lines,
            "blank_lines": self.blank_lines,
            "percentage": round(self.percentage, 2),
        }


@dataclass(frozen=True)
class ModuleCoupling:
    """Robert C. Martin fan-in, fan-out, and instability metrics for a file."""

    path: str
    fan_in: int
    fan_out: int
    instability: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "fan_in": self.fan_in,
            "fan_out": self.fan_out,
            "instability": round(self.instability, 3),
        }


@dataclass(frozen=True)
class CouplingReport:
    """Circular dependency cycles and module coupling metrics."""

    cycles: tuple[tuple[str, ...], ...]
    modules: tuple[ModuleCoupling, ...]
    max_fan_in: int
    max_fan_out: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "cycles": [list(c) for c in self.cycles],
            "modules": [m.to_dict() for m in self.modules],
            "max_fan_in": self.max_fan_in,
            "max_fan_out": self.max_fan_out,
        }


@dataclass(frozen=True)
class DuplicateBlock:
    """A normalized duplicate code block shared across two locations."""

    file_a: str
    line_a: int
    file_b: str
    line_b: int
    line_count: int
    preview: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "file_a": self.file_a,
            "line_a": self.line_a,
            "file_b": self.file_b,
            "line_b": self.line_b,
            "line_count": self.line_count,
            "preview": self.preview,
        }


@dataclass(frozen=True)
class DuplicationReport:
    """Aggregate code duplication summary for a repository."""

    blocks: tuple[DuplicateBlock, ...]
    duplicated_lines: int
    duplication_pct: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "blocks": [b.to_dict() for b in self.blocks],
            "duplicated_lines": self.duplicated_lines,
            "duplication_pct": round(self.duplication_pct, 2),
        }


@dataclass(frozen=True)
class RiskFile:
    """A file scored by Git churn frequency multiplied by complexity."""

    path: str
    commits: int
    lines_changed: int
    max_cc: int
    avg_cc: float
    risk_score: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "commits": self.commits,
            "lines_changed": self.lines_changed,
            "max_cc": self.max_cc,
            "avg_cc": round(self.avg_cc, 2),
            "risk_score": round(self.risk_score, 2),
        }


@dataclass(frozen=True)
class RiskReport:
    """Git churn x complexity risk ranking."""

    days: int
    files: tuple[RiskFile, ...]
    git_available: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "days": self.days,
            "files": [f.to_dict() for f in self.files],
            "git_available": self.git_available,
        }


@dataclass(frozen=True)
class BaselineDiff:
    """Regression comparison between current ScanResult and saved baseline."""

    baseline_score: int
    current_score: int
    score_delta: int
    new_findings: tuple[SecurityFinding, ...]
    resolved_findings: int
    new_hotspots: tuple[FunctionMetric, ...]
    resolved_hotspots: int

    @property
    def has_regressions(self) -> bool:
        return bool(self.new_findings) or bool(self.new_hotspots) or self.score_delta < 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "baseline_score": self.baseline_score,
            "current_score": self.current_score,
            "score_delta": self.score_delta,
            "new_findings": [f.to_dict() for f in self.new_findings],
            "resolved_findings": self.resolved_findings,
            "new_hotspots": [fn.to_dict() for fn in self.new_hotspots],
            "resolved_hotspots": self.resolved_hotspots,
            "has_regressions": self.has_regressions,
        }


@dataclass(frozen=True)
class ScanResult:
    """Complete deterministic analysis output for a repository."""

    root: str
    total_files: int
    total_lines: int
    total_code_lines: int
    total_comment_lines: int
    total_blank_lines: int
    languages: tuple[LanguageSummary, ...]
    files: tuple[FileMetrics, ...]
    hotspots: tuple[FunctionMetric, ...]
    security_findings: tuple[SecurityFinding, ...]
    dependencies: tuple[DependencyEdge, ...]
    health: HealthReport
    tree: str
    coupling: CouplingReport | None = None
    duplication: DuplicationReport | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "root": self.root,
            "total_files": self.total_files,
            "total_lines": self.total_lines,
            "total_code_lines": self.total_code_lines,
            "total_comment_lines": self.total_comment_lines,
            "total_blank_lines": self.total_blank_lines,
            "languages": [lang.to_dict() for lang in self.languages],
            "files": [file.to_dict() for file in self.files],
            "hotspots": [fn.to_dict() for fn in self.hotspots],
            "security_findings": [f.to_dict() for f in self.security_findings],
            "dependencies": [edge.to_dict() for edge in self.dependencies],
            "health": self.health.to_dict(),
            "tree": self.tree,
        }
        if self.coupling is not None:
            data["coupling"] = self.coupling.to_dict()
        if self.duplication is not None:
            data["duplication"] = self.duplication.to_dict()
        return data
