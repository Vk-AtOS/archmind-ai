from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed settings, loaded from environment (prefix ARCHMIND_) or .env. See .env.example."""

    model_config = SettingsConfigDict(env_prefix="ARCHMIND_", env_file=".env", extra="ignore")

    env: str = "dev"
    database_url: str = "postgresql+psycopg://archmind:archmind@localhost:55432/archmind"
    # Where users reach the app. Outside dev the session cookie is Secure, so this must be https.
    public_url: str = "http://localhost:3000"
    # Chat assistant (ARCH-201, ADR-006): "mock" is the built-in deterministic assistant, no network;
    # "anthropic" calls Claude and reads its key ONLY from the ANTHROPIC_API_KEY environment variable
    # at call time (never a setting, so it cannot appear in a settings dump).
    llm_provider: str = "mock"
    llm_model: str = "claude-fable-5-2"
    llm_timeout_s: float = Field(default=60.0, gt=0, le=600)
    llm_max_tokens: int = Field(default=2000, ge=256, le=16000)
    assistant_messages_per_minute: int = Field(default=20, ge=1)
    log_level: str = "INFO"
    # /metrics is disabled (404) until a token is set; scrapers send `Authorization: Bearer <token>`.
    metrics_token: str = ""
    # Days after a project's last activity before `python -m archmind.cli retention` lists it for
    # removal. 0 keeps everything (the default). See docs/data-export.md.
    retention_days: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _secure_cookie_needs_https(self) -> "Settings":
        if self.env != "dev" and not self.public_url.lower().startswith("https://"):
            raise ValueError(
                f"ARCHMIND_ENV={self.env!r} marks the session cookie Secure, but ARCHMIND_PUBLIC_URL="
                f"{self.public_url!r} is not https: browsers drop the cookie and login silently fails. "
                "Serve the app over HTTPS and set ARCHMIND_PUBLIC_URL to its https:// address, "
                "or use ARCHMIND_ENV=dev for local HTTP."
            )
        return self


settings = Settings()
