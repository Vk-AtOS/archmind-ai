"""Chat providers (ARCH-201, ARCH-93). ARCHMIND_LLM_PROVIDER picks one: `mock` (default) or `anthropic`."""

from archmind.assistant.providers.base import Provider, ProviderUnavailable, Turn
from archmind.config import settings

__all__ = ["Provider", "ProviderUnavailable", "Turn", "get_provider"]


def get_provider() -> Provider:
    """The configured provider. An unknown name is an error, never a silent fall back to the mock."""
    name = settings.llm_provider.strip().lower()
    if name == "mock":
        from archmind.assistant.providers.mock import MockProvider

        return MockProvider()
    if name == "anthropic":
        from archmind.assistant.providers.claude import ClaudeProvider

        return ClaudeProvider()
    raise ProviderUnavailable(
        f"ARCHMIND_LLM_PROVIDER={settings.llm_provider!r} is not one of: mock, anthropic."
    )
