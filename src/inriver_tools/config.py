"""Configuration resolution: CLI flags > env vars > .env file > defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

DEFAULT_BASE_URL = "https://apiuse.productmarketingcloud.com/api/v1.0.0"


@dataclass
class AppConfig:
    api_key: str
    base_url: str = field(default=DEFAULT_BASE_URL)


def resolve_config(
    api_key: str | None = None,
    base_url: str | None = None,
) -> AppConfig:
    """Resolve config from CLI flags > env vars > .env file > defaults."""
    load_dotenv()

    resolved_key = api_key or os.environ.get("IR_API_KEY")
    if not resolved_key:
        raise SystemExit(
            "Error: API key required. Set IR_API_KEY env var, add it to .env, "
            "or pass --api-key."
        )

    resolved_url = base_url or os.environ.get("IR_BASE_URL", DEFAULT_BASE_URL)
    resolved_url = resolved_url.rstrip("/")

    return AppConfig(api_key=resolved_key, base_url=resolved_url)
