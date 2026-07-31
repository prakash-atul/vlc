"""Backend runtime configuration, sourced from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable server settings.

    All values have sane defaults so the server runs with zero configuration
    for local development.
    """

    host: str = "0.0.0.0"
    port: int = 8000
    #: Comma-separated allowed CORS origins, or "*" for any.
    cors_origins: str = "*"

    @staticmethod
    def from_env() -> "Settings":
        return Settings(
            host=os.getenv("WATCH_TOGETHER_HOST", "0.0.0.0"),
            port=int(os.getenv("WATCH_TOGETHER_PORT", "8000")),
            cors_origins=os.getenv("WATCH_TOGETHER_CORS", "*"),
        )


settings = Settings.from_env()
