"""Application configuration, sourced entirely from the environment.

No credential has a default. If ``COGNODB_URI`` or ``COGNODB_PASSWORD`` are
missing the process refuses to start, which is a better failure than booting
successfully and then timing out on every request.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent

# The Neo4j driver accepts these; CognoDB Cloud issues `bolt+s://` URIs.
ALLOWED_URI_SCHEMES = {"bolt", "bolt+s", "bolt+ssc", "neo4j", "neo4j+s", "neo4j+ssc"}


class ConfigurationError(RuntimeError):
    """Raised when the environment is missing or malformed."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    cognodb_uri: str
    cognodb_user: str = "cognodb"
    cognodb_password: str
    cognodb_database: str | None = None

    # The free c0 instance has 256 MB of RAM. Every variable-length traversal in
    # this application is bounded, and this is the ceiling those bounds respect.
    max_traversal_depth: int = Field(default=6, ge=1, le=10)

    # 25% is the beneficial-owner threshold under FATF, EU AMLD and FinCEN's
    # Corporate Transparency Act. 50% is OFAC's aggregation rule.
    default_ubo_threshold: float = Field(default=25.0, ge=0.0, le=100.0)
    sanctions_control_threshold: float = Field(default=50.0, ge=0.0, le=100.0)

    query_timeout_seconds: int = Field(default=15, ge=1, le=120)

    cors_origins: str = "http://localhost:5173"
    log_level: str = "INFO"

    @field_validator("cognodb_uri")
    @classmethod
    def _validate_uri(cls, value: str) -> str:
        value = value.strip()
        if "<" in value or ">" in value:
            raise ValueError(
                "COGNODB_URI still contains the placeholder from .env.example. "
                "Replace it with the bolt+s:// URI from your CognoDB console."
            )
        scheme = urlparse(value).scheme
        if scheme not in ALLOWED_URI_SCHEMES:
            raise ValueError(
                f"COGNODB_URI scheme {scheme!r} is not supported. "
                f"Expected one of: {', '.join(sorted(ALLOWED_URI_SCHEMES))}."
            )
        return value

    @field_validator("cognodb_password")
    @classmethod
    def _validate_password(cls, value: str) -> str:
        if not value.strip() or "<" in value:
            raise ValueError(
                "COGNODB_PASSWORD is empty or still a placeholder. It is shown "
                "exactly once when the CognoDB instance is created."
            )
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def web_dist_dir(self) -> Path:
        return BASE_DIR / "web" / "dist"

    def redacted_uri(self) -> str:
        """The URI with any embedded credentials stripped, safe to log."""
        parsed = urlparse(self.cognodb_uri)
        return f"{parsed.scheme}://{parsed.hostname or ''}"


@lru_cache
def get_settings() -> Settings:
    try:
        return Settings()  # type: ignore[call-arg]  # values come from the environment
    except Exception as exc:  # pydantic ValidationError, surfaced with guidance
        raise ConfigurationError(
            f"Invalid configuration.\n{exc}\n\n"
            "Copy .env.example to .env and fill in your CognoDB connection "
            "details, or set the equivalent environment variables."
        ) from exc
