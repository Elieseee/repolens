# RepoLens

[![CI](https://github.com/Elieseee/repolens/actions/workflows/ci.yml/badge.svg)](https://github.com/Elieseee/repolens/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen)](#installation)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**RepoLens** is a zero-dependency Python CLI that combines deterministic static analysis with optional multi-LLM architectural reasoning. Point it at any repository to compute health scores, AST cyclomatic complexity hotspots, redacted secret & vulnerability findings, Mermaid dependency graphs, and SARIF 2.1.0 reports ready for GitHub Code Scanning.

---

## Features

- **Zero Runtime Dependencies** — Built entirely on the Python 3.10+ standard library (`ast`, `re`, `json`, `urllib.request`, `dataclasses`).
- **Polyglot Scanner** — Recognizes 30+ languages, honors `.gitignore` rules, skips binary/oversized files, and classifies code, comment, and blank lines accurately.
- **Complexity & Hotspots** — Exact Python AST McCabe cyclomatic complexity and max nesting depth, plus structural complexity heuristics for TypeScript, JavaScript, Go, Rust, Java, C#, C, and C++.
- **Secret & Sink Scanner** — Detects cloud keys, provider tokens, private keys, hardcoded credentials, high-entropy assignments, and dangerous execution/deserialization/XSS sinks. All matched secret values are automatically redacted before output.
- **100-Point Health Score** — Evaluates Documentation, Licensing, Testing, CI/CD, Hygiene, Complexity, and Security with actionable recommendations and shields.io badges.
- **Mermaid Architecture Graphs** — Resolves internal imports into clean, grouped `flowchart` diagrams with zero external rendering tools.
- **CI-Ready Outputs** — Terminal, JSON, Markdown, and valid **SARIF 2.1.0** output with `--fail-under` and `--fail-on-secrets` quality gates.
- **Multi-LLM Architect Agent** — Optional grounded prompts for `review`, `onboard`, `refactor`, and `readme` workflows via OpenAI, Anthropic, Gemini, or local Ollama — plus `--dry-run` prompt inspection with token estimation.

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
repolens scan . --fail-under 85 --fail-on-secrets

# Export valid SARIF 2.1.0 for GitHub Code Scanning
repolens scan . --format sarif --output repolens.sarif

# Export Markdown or JSON report
repolens scan . --format markdown --output AUDIT.md
repolens scan . --format json --output audit.json
```

Example terminal output:

```text
RepoLens v1.0.0 — Repository Intelligence Report
================================================
Root:       /workspace/repolens
Score:      98/100  (Grade: A+)
Files:      24 | Code: 1,840 | Comments: 120 | Blank: 310

Health Checks
  [PASS] Documentation     15.0/15  README.md present (4,120 chars)
  [PASS] Licensing         10.0/10  LICENSE present
  [PASS] Testing           20.0/20  8 test files detected
  [PASS] CI/CD             15.0/15  .github/workflows/ci.yml configured
  [PASS] Repo Hygiene      10.0/10  .gitignore and pyproject.toml present
  [PASS] Code Complexity   13.5/15  Low hotspot ratio
  [PASS] Security Posture  15.0/15  0 findings detected
```

### 2. Architecture Graph (`arch`)

```bash
repolens arch . --direction LR --output ARCHITECTURE.mmd
```

### 3. AI Architect Agent (`ai`)

Preview the grounded context and estimated token count offline:

```bash
repolens ai . --task review --dry-run
```

Run live with any supported provider:

```bash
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

`--provider auto` automatically picks the first configured API key in the environment (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`).

### 4. Health Badge (`badge`)

```bash
repolens badge .
```

### Inline Suppression

To explicitly suppress an intentional finding (for example, a test helper or regex definition), add `repolens-ignore` on that line:

```python
pattern = r"..."  # repolens-ignore
```

---

## GitHub Actions Integration

```yaml
name: RepoLens Quality Gate
on: [push, pull_request]

jobs:
  audit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install git+https://github.com/Elieseee/repolens.git
      - run: repolens scan . --fail-under 85 --fail-on-secrets
      - run: repolens scan . --format sarif --output repolens.sarif
```

---

## Architecture

```text
src/repolens/
├── models.py      # Immutable, typed dataclasses with JSON serialization
├── scanner.py     # .gitignore-aware file walker, line classifier, tree builder
├── complexity.py  # Python AST McCabe complexity & polyglot import graph
├── security.py    # Redacted secret detection & dangerous code sink rules
├── health.py      # 100-point weighted engineering health scoring
├── diagram.py     # Sanitized Mermaid flowchart generator
├── formatters.py  # Terminal, JSON, Markdown, SARIF 2.1.0 & badge formatters
├── agent.py       # Grounded prompt builder & zero-dep multi-LLM HTTP client
└── cli.py         # Argparse CLI entrypoint and quality-gate exit codes
```

---

## Development

```bash
ruff check src tests
ruff format --check src tests
mypy src
pytest -v
repolens scan . --fail-under 90 --fail-on-secrets
```

## License

Released under the [MIT License](LICENSE).
