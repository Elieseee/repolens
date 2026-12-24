# ADR 003: Baseline Snapshots & Regression Gating

## Status
Accepted (v2.0)

## Context
Adopting strict quality gates on legacy repositories often fails on day one due to pre-existing hotspots or historical findings. Teams need a way to freeze existing debt and block only **new** regressions in pull requests.

## Decision
Add `repolens baseline` to persist a JSON snapshot containing:
- Overall health score and grade
- Redacted finding fingerprints (`sha256(rule_id|file_path|snippet)[:16]`)
- Existing complexity hotspot map (`file_path::function -> CC`)

Running `repolens scan --baseline .repolens-baseline.json --no-regression` exits non-zero only if the score drops, a new finding fingerprint appears, or a hotspot exceeds `max_complexity` (or worsens past its recorded CC).

## Consequences
- **Positive:** Incremental adoption on large brownfield repos without storing plaintext secrets in baseline files.
- **Negative:** Renaming a file or refactoring a snippet changes its fingerprint, appearing as 1 resolved + 1 new item.
