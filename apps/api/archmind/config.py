from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed settings, loaded from environment (prefix ARCHMIND_) or .env. See .env.example."""

    model_config = SettingsConfigDict(env_prefix="ARCHMIND_", env_file=".env", extra="ignore")

    env: str = "dev"
    database_url: str = "postgresql+psycopg://archmind:archmind@localhost:55432/archmind"
    # Where users reach the app. Outside dev the session cookie is Secure, so this must be https.
    public_url: str = "http://localhost:3000"
    # RESERVED, nothing reads it yet (ADR-006: deterministic mock by default; real providers opt in).
    llm_provider: str = "mock"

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
