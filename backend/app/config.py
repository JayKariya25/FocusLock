"""Process-level configuration from environment variables / .env.

User-facing settings (targets, windows, allowlists) live in the database and are
edited from the dashboard — see app.models.config.UserSettings.
"""

from functools import lru_cache

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_SECRET_HINT = (
    "must be a random string of at least 32 characters — generate one with "
    "python -c 'import secrets; print(secrets.token_urlsafe(48))'"
)


class AppConfig(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://focuslock:focuslock@localhost:5432/focuslock"
    jwt_secret: SecretStr
    otp_pepper: SecretStr
    user_token_ttl_minutes: int = Field(default=720, ge=5, le=60 * 24 * 30)
    pairing_code_ttl_minutes: int = Field(default=10, ge=1, le=60)
    cors_origins: list[str] = ["http://localhost:5173"]

    @field_validator("jwt_secret", "otp_pepper")
    @classmethod
    def _must_be_strong(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if len(raw) < 32 or raw.startswith("change-me"):
            raise ValueError(_SECRET_HINT)
        return value


@lru_cache
def get_config() -> AppConfig:
    return AppConfig()  # type: ignore[call-arg]  # values come from the environment
