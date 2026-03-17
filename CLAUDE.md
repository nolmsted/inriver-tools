# inriver-tools

CLI tool for managing inRiver Connect extensions via the REST API. Primary use case is batch duplicating extensions with different settings.

## Tech Stack

- **Python 3.13** (venv at `.venv/`, activate with `source .venv/bin/activate`)
- **Typer** for CLI framework
- **httpx** for HTTP client
- **Pydantic v2** for data models (all models use `by_alias=True` for camelCase API serialization)
- **PyYAML** for manifest parsing
- **Rich** for console output (tables, colors, progress bars)

## Project Layout

```
src/inriver_tools/
├── cli.py              # Typer app, command groups (extensions, settings, packages), error handling decorator
├── client.py           # InRiverClient - all HTTP calls, custom exceptions, retry logic for 429s
├── models.py           # Pydantic models for API objects, export format, duplication manifests
├── config.py           # Config resolution: CLI flags > env vars > .env > defaults
├── export_import.py    # Export/import orchestration (fetches extension + settings + filters)
├── duplicate.py        # Batch duplication logic, YAML manifest parsing, 3-layer settings merge
└── display.py          # Rich table formatters and console output helpers
```

## Key Commands

```bash
pip install -e .                                      # Install in dev mode
inriver-tools --help                                  # Show all commands
inriver-tools extensions list                         # List extensions
inriver-tools extensions export <ID>                  # Export to JSON
inriver-tools extensions import <file> --dry-run      # Preview import
inriver-tools extensions batch-duplicate <manifest>   # Batch duplicate from YAML
```

## inRiver API

- **Auth**: `X-inRiver-APIKey` header (set via `IR_API_KEY` env var or `--api-key` flag)
- **Base URL**: `https://apiuse.productmarketingcloud.com/api/v1.0.0` (set via `IR_BASE_URL` or `--base-url`)
- **Swagger**: `https://api-prod1a-use.productmarketingcloud.com/swagger/v1/swagger.json`
- API uses camelCase field names; Pydantic models use snake_case with `Field(alias="camelCase")`

## Architecture Patterns

- **All HTTP calls go through `InRiverClient`** in `client.py`. Never construct HTTP requests elsewhere.
- **Error handling**: Custom exception hierarchy in `client.py` (`AuthenticationError`, `NotFoundError`, `ConflictError`, `RateLimitError`). CLI commands use the `@handle_errors` decorator from `cli.py`.
- **Export format**: JSON file containing extension definition + settings + filter configurations as a single `ExtensionExport` model.
- **Batch duplication**: YAML manifest with 3-layer settings merge (source -> defaults -> per-duplicate). Only overridden settings need to be specified.
- **New extensions are created disabled** by default so the user can verify before enabling.

## Conventions

- Keep all models in `models.py` with `ConfigDict(populate_by_name=True)` so both snake_case and camelCase work.
- Use `model.model_dump(by_alias=True)` when serializing for API requests or JSON export.
- CLI commands should support `--format json` for machine-readable output and `--dry-run` for destructive operations.
- Do not store secrets in code or committed files. API keys come from env vars or `.env` (which is gitignored).
