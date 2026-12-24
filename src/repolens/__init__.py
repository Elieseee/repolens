"""RepoLens: Hybrid static analysis and multi-LLM codebase intelligence CLI."""

from __future__ import annotations

from repolens.models import HealthReport, ScanResult
from repolens.scanner import scan_repository

__version__ = "1.2.0"

__all__ = ["HealthReport", "ScanResult", "__version__", "scan_repository"]
