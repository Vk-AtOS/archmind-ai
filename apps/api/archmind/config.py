from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed settings, loaded from environment (prefix ARCHMIND_) or .env. See .env.example."""

    model_config = SettingsConfigDict(env_prefix="ARCHMIND_", env_file=".env", extra="ignore")

    env: str = "dev"
    database_url: str = "postgresql+psycopg://archmind:archmind@localhost:55432/archmind"
    redis_url: str = "redis://localhost:6379/0"
    s3_endpoint: str = "http://localhost:9000"
    s3_bucket: str = "archmind"
    # ADR-006: deterministic mock provider by default; real providers are opt-in.
    llm_provider: str = "mock"
    log_level: str = "INFO"
    # /metrics is disabled (404) until a token is set; scrapers send `Authorization: Bearer <token>`.
    metrics_token: str = ""
    # Days after a project's last activity before `python -m archmind.cli retention` lists it for
    # removal. 0 keeps everything (the default). See docs/data-export.md.
    retention_days: int = Field(default=0, ge=0)


settings = Settings()
