# Contributing

## Setup

```bash
uv sync
make install
uv run pytest -q
uv run ruff check src tests
```

## Development rules

- Keep tests offline by default; live/API tests must use the `live` marker.
- Never commit `.env`, private keys, API keys, credentials, or generated artifacts.
- Run `make secrets-check` before pushing.
- Review every change to `tests/fixtures/recorded/` for provenance and stale or sensitive content.
- Keep the dependency direction documented in `README.md` intact.
- Add or update tests for behavior changes.

## Pull requests

Use a concise description, list verification commands, and note any live credentials or services required for testing. Do not include secrets or private incident details in pull-request text.
