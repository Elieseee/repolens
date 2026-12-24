# RepoLens

[![CI](https://github.com/Elieseee/repolens/actions/workflows/ci.yml/badge.svg)](https://github.com/Elieseee/repolens/actions/workflows/ci.yml)
[![Live Report](https://img.shields.io/badge/live%20report-100%2F100%20A%2B-34d399?logo=githubpages&logoColor=white)](https://elieseee.github.io/repolens/)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen)](#installation)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**RepoLens** is a zero-dependency Python CLI that combines deterministic static analysis with optional multi-LLM architectural reasoning. Point it at any repository (or just a Git branch/PR via `repolens diff`) to compute **100-point health scores**, AST cyclomatic complexity hotspots, redacted secret & vulnerability findings, Mermaid dependency graphs, valid **SARIF 2.1.0** reports, and a **standalone interactive HTML audit dashboard**.

**[View Live Self-Audit Report](https://elieseee.github.io/repolens/)**

![RepoLens Interactive HTML Audit Dashboard](docs/screenshots/repolens-html-report.png)

---

## Features

- **Zero Runtime Dependencies** — Built entirely on the Python 3.10+ standard library (`ast`, `re`, `json`, `urllib.request`, `dataclasses`, plus a pure-Python TOML fallback for Python 3.10).
- **Polyglot Scanner** — Recognizes 30+ languages, honors `.gitignore` rules, automatically skips binary files, oversized files, and generated lockfiles (`package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `poetry.lock`, `Cargo.lock`, `uv.lock`).
- **PR Diff Auditing (`repolens diff`)** — Scope audits strictly to working-tree changes, staged files (`--staged`), or changes against a base branch (`--base origin/main`) for lightning-fast CI gates.
- **Interactive HTML Dashboard (`--format html`)** — Zero-CDN, XSS-safe dark-mode HTML5 dashboard with SVG score ring, 7 health check cards, language bars, live-filterable complexity hotspots table, Mermaid copy block, and repository layout.
- **Complexity & Hotspots** — Exact Python AST McCabe cyclomatic complexity and max nesting depth (properly handling `elif` sibling chains), plus structural complexity heuristics for TypeScript, JavaScript, Go, Rust, Java, C#, C, and C++.
- **Secret & Sink Scanner** — Detects cloud keys, provider tokens, private keys, hardcoded credentials, high-entropy assignments, and dangerous execution/deserialization/XSS sinks. All matched secret values are automatically redacted before output.
- **Configurable via `.repolens.toml`** — Set `fail_under`, `max_complexity`, `max_function_lines`, `exclude`, and `disabled_rules` in `.repolens.toml` or `[tool.repolens]` inside `pyproject.toml`.
- **Multi-LLM Architect Agent** — Optional grounded prompts for `review`, `onboard`, `refactor`, and `readme` workflows via Gemini, OpenAI, Anthropic, or local Ollama — plus `--dry-run` prompt inspection with token estimation.

---

## Installation

```bash
git clone https://github.com/Elieseee/repolens.git
cd repolens
pip install .
```

For development (linting, strict typing, and tests):

```bash
pip install -e ".[dev]"
```

You can also run directly without installing:

```bash
PYTHONPATH=src python -m repolens scan .
```

---

## Usage

### 1. Repository Audit (`scan`)

```bash
# Executive terminal report
repolens scan .

# Enforce quality gates in CI
repolens scan . --fail-under 90 --fail-on-secrets

# Generate a standalone interactive HTML dashboard
repolens scan . --format html --output site/index.html

# Export valid SARIF 2.1.0 for GitHub Code Scanning
repolens scan . --format sarif --output repolens.sarif

# Export Markdown or JSON report
repolens scan . --format markdown --output AUDIT.md
repolens scan . --format json --output audit.json
```

### 2. PR / Branch Diff Audit (`diff`)

```bash
# Audit only working-tree and untracked changes
repolens diff . --fail-on-secrets

# Audit staged files before committing
repolens diff . --staged --fail-on-secrets

# Audit changes introduced by a pull request branch
repolens diff . --base origin/main --max-complexity 15 --fail-on-secrets
```

### 3. Configuration (`.repolens.toml`)

```toml
fail_under = 90
max_complexity = 15
max_function_lines = 80
exclude = ["generated/", "docs/vendor/*"]
disabled_rules = []
```

You can place the same options under `[tool.repolens]` in `pyproject.toml`.

### 4. Architecture Graph (`arch`)

```bash
repolens arch . --direction LR --output ARCHITECTURE.mmd
```

### 5. AI Architect Agent (`ai`)

```bash
# Inspect grounded prompt and token estimate offline
repolens ai . --task review --dry-run

# Run live with any supported provider
repolens ai . --task onboard --provider gemini
repolens ai . --task refactor --provider openai --model gpt-4o-mini
repolens ai . --task readme --provider anthropic
repolens ai . --task review --provider ollama --model llama3.1
```

| Provider | Flag | Environment Variable | Default Model |
|---|---|---|---|
| Gemini | `--provider gemini` | `GEMINI_API_KEY` | `gemini-2.5-flash` |
| OpenAI | `--provider openai` | `OPENAI_API_KEY` | `gpt-4o-mini` |
| Anthropic | `--provider anthropic` | `ANTHROPIC_API_KEY` | `claude-3-5-sonnet-latest` |
| Ollama (local) | `--provider ollama` | None required | `llama3.1` |

### 6. Health Badge (`badge`)

```bash
repolens badge .
```

### Inline Suppression

Add `repolens-ignore` on any intentional line (such as a regex rule definition or fixture helper):

```python
pattern = r"..."  # repolens-ignore
```

---

## Architecture

```text
src/repolens/
├── models.py       # Immutable, typed dataclasses with JSON serialization
├── config.py       # `.repolens.toml` & `[tool.repolens]` loader (Py3.10 fallback)
├── scanner.py      # .gitignore & lockfile-aware walker, line classifier, tree builder
├── complexity.py   # Python AST McCabe complexity & polyglot import graph
├── security.py     # Redacted secret detection & dangerous code sink rules
├── health.py       # 100-point weighted engineering health scoring
├── diff.py         # Git diff scoping for PR & staged audits
├── diagram.py      # Sanitized Mermaid flowchart generator
├── formatters.py   # Terminal, JSON, Markdown, SARIF 2.1.0 & badge formatters
├── html_report.py  # Standalone zero-CDN, XSS-safe interactive HTML dashboard
├── agent.py        # Grounded prompt builder & zero-dep multi-LLM HTTP client
└── cli.py          # Argparse CLI entrypoint and quality-gate exit codes
```

---

## Development

```bash
ruff check src tests
ruff format --check src tests
mypy src
pytest -v
repolens scan . --fail-under 95 --fail-on-secrets
```

## License

Released under the [MIT License](LICENSE).
