"""The provider interface (ARCH-201, ARCH-93): one method, so the web app and the API do not care
whether the built-in parser or a language model answers."""

from typing import Protocol

from archmind.assistant.schemas import EditProposal, Reply
from archmind.assistant.tools import ToolContext


class Turn:
    """One earlier message, text only (a proposal is reduced to its summary line)."""

    def __init__(self, role: str, text: str, proposal: EditProposal | None = None) -> None:
        self.role = role
        self.text = text
        self.proposal = proposal


class Provider(Protocol):
    name: str  # "mock" | "anthropic"
    label: str  # shown in the web app

    def available(self) -> str | None:
        """None when it can answer, else a plain-language reason it cannot (e.g. no API key)."""

    def reply(self, ctx: ToolContext, text: str, history: list[Turn]) -> Reply:
        """Answer one user message. Never saves anything: it can only call the tools in assistant.tools."""


class ProviderUnavailable(Exception):
    """The configured provider cannot answer right now. The message is safe to show: it holds no secrets."""
