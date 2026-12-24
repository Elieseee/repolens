# RepoLens v2.0

[![CI](https://github.com/Elieseee/repolens/actions/workflows/ci.yml/badge.svg)](https://github.com/Elieseee/repolens/actions/workflows/ci.yml)
[![Live Report](https://img.shields.io/badge/live%20report-100%2F100%20A%2B-34d399?logo=githubpages&logoColor=white)](https://elieseee.github.io/repolens/)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen)](#installation)
[![GitHub Action](https://img.shields.io/badge/GitHub_Action-v2-2088FF?logo=githubactions&logoColor=white)](action.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**RepoLens** is a zero-dependency Python 3.10+ static analysis platform, **reusable GitHub Action (`uses: Elieseee/repolens@v2`)**, and optional multi-LLM codebase intelligence CLI. Audit any repository (or just a PR diff) for **100-point health scores**, AST cyclomatic complexity, **circular import cycles**, **normalized code clones**, **Git churn × complexity risk**, **baseline regression gating**, **14 redacted security rules (`SEC001`–`SEC107`)**, valid **SARIF 2.1.0**, and a **standalone interactive HTML v2 dashboard**.

**[View Live Self-Audit Report](https://elieseee.github.io/repolens/)** · **[Benchmarks](docs/BENCHMARKS.md)** · **[ADRs](docs/adr/)**

![RepoLens Interactive HTML Audit Dashboard](docs/screenshots/repolens-html-report.png)

---

## Use as a Reusable GitHub Action

Drop RepoLens into any repository in 6 lines — **zero pip installs**, outputs score/grade/findings/cycles, posts a Markdown job summary, and optionally emits SARIF 2.1.0 or an interactive HTML dashboard:

```yaml
- uses: Elieseee/repolens@v2
  with:
    fail-under: "90"
    fail-on-secrets: "true"
    fail-on-cycles: "true"
    sarif-file: "repolens.sarif"
    html-file: "site/index.html"
```

Outputs: `score`, `grade`, `findings-count`, `cycles-count`.

---

## What's New in v2.0

- **Reusable Composite Action (`action.yml`)** — Dogfooded in our own CI pipeline (`uses: ./`) plus PyPI-ready packaging (`py.typed` + `python -m build` + `twine check`).
- **Circular Dependency & Coupling Analyzer (`repolens cycles`)** — Detects canonical elementary import cycles and computes Robert C. Martin **Fan-In**, **Fan-Out**, and **Instability (`I`)** per module.
- **Normalized Code Clone Detector (`repolens clones`)** — Rolling `sha256` token-normalized window hashing finds cross-file duplicate blocks with zero dependencies.
- **Git Churn × Complexity Risk Matrix (`repolens risk`)** — Ranks files where high commit churn collides with high cyclomatic complexity.
- **Baseline Regression Gating (`repolens baseline` / `--no-regression`)** — Freeze legacy debt via redacted fingerprints and fail PRs only on **new** findings, worse hotspots, or score drops.
- **14 Security Rules (`SEC001`–`SEC107`)** — Adds database URI credentials (`SEC007`), hardcoded JWTs (`SEC008`), SQL f-string interpolation (`SEC105`), disabled TLS verification (`SEC106`), and weak hashes (`SEC107`).
- **HTML Dashboard v2** — Sortable complexity columns (`CC`, `Lines`, `Nesting`), Architecture Coupling & Cycles panel, Code Duplication KPI, and severity filter pills on security findings. Zero CDN, XSS-safe.

---

## Benchmarks (Python `3.13.17`, Zero Dependencies)

| Repository | Files | Code LOC | Total Time | Throughput | Cycles | Duplication |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `repolens` | 46 | 4,732 | **922.5 ms** | **5,554 LOC/s** | 0 | 0.0% |
| `sentinel-ops` | 136 | 10,307 | **1,453.9 ms** | **8,484 LOC/s** | 0 | 0.3% |

See [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md) for the full phase breakdown.

---

## Installation

```bash
git clone https://github.com/Elieseee/repolens.git
cd repolens
pip install .
```

For development:

```bash
pip install -e ".[dev]"
```

---

## CLI Usage

```bash
# Executive audit, quality gates, HTML v2, or SARIF 2.1.0
repolens scan . --fail-under 95 --fail-on-secrets --fail-on-cycles
repolens scan . --format html --output site/index.html
repolens scan . --format sarif --output repolens.sarif

# Baseline regression gating
repolens baseline . --output .repolens-baseline.json
repolens scan . --baseline .repolens-baseline.json --no-regression

# Architecture, clones, churn risk & PR diff
repolens cycles . --fail-on-cycles
repolens clones . --min-lines 8
repolens risk . --days 90 --format markdown
repolens diff . --base origin/main --fail-on-secrets
repolens arch . --direction LR --output ARCHITECTURE.mmd
repolens badge .

# Optional grounded multi-LLM architect agent
repolens ai . --task review --dry-run
repolens ai . --task refactor --provider gemini
```

### Configuration (`.repolens.toml` or `[tool.repolens]`)

```toml
fail_under = 90
max_complexity = 15
max_function_lines = 80
exclude = ["generated/", "docs/vendor/*"]
disabled_rules = []
```

---

## Architecture

```text
src/repolens/
├── models.py       # Immutable typed dataclasses & JSON serialization
├── config.py       # `.repolens.toml` & `[tool.repolens]` loader (Py 3.10 fallback)
├── scanner.py      # .gitignore & lockfile-aware walker, line classifier, tree builder
├── complexity.py   # Python AST McCabe complexity & polyglot import graph
├── coupling.py     # Elementary cycle detector & Fan-In / Fan-Out / Instability
├── duplication.py  # Normalized rolling-window SHA-256 clone detector
├── churn.py        # Git churn x complexity risk matrix
├── baseline.py     # Redacted baseline snapshots & regression gating
├── security.py     # 14 redacted secret & dangerous sink rules (SEC001–SEC107)
├── health.py       # 100-point weighted engineering health scoring
├── diff.py         # Git diff scoping for PR & staged audits
├── diagram.py      # Sanitized Mermaid flowchart generator
├── formatters.py   # Terminal, JSON, Markdown, SARIF 2.1.0, badge & v2 reports
├── html_report.py  # Standalone zero-CDN, XSS-safe interactive HTML v2 dashboard
├── agent.py        # Grounded prompt builder & zero-dep multi-LLM HTTP client
└── cli.py          # Argparse CLI entrypoint and quality-gate exit codes
```

## Architecture Decision Records

- [ADR 001 — Zero Runtime Dependencies](docs/adr/001-zero-dependency-stdlib.md)
- [ADR 002 — Deterministic AST + Polyglot Heuristics Before Optional LLMs](docs/adr/002-deterministic-ast-and-polyglot-analysis.md)
- [ADR 003 — Baseline Snapshots & Regression Gating](docs/adr/003-baseline-regression-gating.md)

## Development

```bash
ruff check src tests
ruff format --check src tests
mypy src
pytest -v
repolens scan . --fail-under 100 --fail-on-secrets --fail-on-cycles
```

## License

Released under the [MIT License](LICENSE).
