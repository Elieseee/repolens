# Contributing to RepoLens

Thank you for contributing to RepoLens.

## Development Setup

```bash
git clone https://github.com/Elieseee/repolens.git
cd repolens
python -m pip install -e ".[dev]"
```

## Quality Checks

Run the same checks enforced in CI before opening a pull request:

```bash
ruff check src tests
ruff format --check src tests
mypy src
pytest -v
repolens scan . --fail-under 90 --fail-on-secrets
```

## Pull Request Checklist

- Keep runtime dependencies at zero (Python 3.10+ standard library only).
- Maintain strict type annotations compatible with `mypy --strict`.
- Add or update unit tests in `tests/` using `unittest.TestCase`.
- Never commit real or literal secret-like strings in tests or documentation; build synthetic tokens dynamically at runtime.
- Follow [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`).
