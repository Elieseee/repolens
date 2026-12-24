# ADR 002: Deterministic AST + Polyglot Heuristics Before Optional LLMs

## Status
Accepted (v1.0, expanded in v2.0)

## Context
Pure LLM code reviews are non-deterministic, slow, and prone to hallucinating line numbers or missing exact import cycles and security patterns.

## Decision
Compute all health scores, McCabe cyclomatic complexity, circular dependencies (`coupling.py`), normalized duplicate blocks (`duplication.py`), Git churn risk (`churn.py`), and 14 secret/sink security rules (`SEC001`–`SEC107`) deterministically in Python first. Pass only compact, grounded summaries to optional LLM providers (`repolens ai`).

## Consequences
- **Positive:** Reproducible CI quality gates, SARIF 2.1.0 output suitable for GitHub Code Scanning, and zero API key requirement for core audits.
- **Negative:** Non-Python complexity relies on structural token heuristics rather than full language grammars.
