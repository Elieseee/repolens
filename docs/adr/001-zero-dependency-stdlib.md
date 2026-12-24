# ADR 001: Zero Runtime Dependencies (Python 3.10+ Stdlib Only)

## Status
Accepted (v1.0, maintained in v2.0)

## Context
Static analysis CLIs are frequently embedded in ephemeral CI runners, pre-commit hooks, and air-gapped developer machines. Installing dozens of transitive dependencies slows execution and widens supply-chain attack surface.

## Decision
Build RepoLens strictly on the Python 3.10+ standard library (`ast`, `hashlib`, `json`, `re`, `subprocess`, `urllib.request`, `dataclasses`, `html`, and a compact TOML parser fallback for Python 3.10). Zero runtime dependencies are declared in `pyproject.toml`.

## Consequences
- **Positive:** Instant execution via `PYTHONPATH=src python -m repolens` (used directly by our composite GitHub Action `action.yml`), zero supply-chain bloat, identical behavior on Linux and Windows.
- **Negative:** Polyglot parsers and the YAML/TOML helpers remain intentionally lightweight rather than wrapping full language-specific compilers.
