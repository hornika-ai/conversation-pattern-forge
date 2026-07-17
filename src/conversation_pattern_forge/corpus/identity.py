"""Explicit identity boundaries for source, corpus, evidence, and future privacy."""

from __future__ import annotations

from dataclasses import dataclass


PSEUDONYMOUS_IDENTITY_STATUS = "not_implemented"


@dataclass(frozen=True, slots=True)
class SourceIdentity:
    """Reader-internal Parser identity; never serialized into aggregate outputs."""

    conversation_id: str
    message_id: str | None = None
    node_id: str | None = None


@dataclass(frozen=True, slots=True)
class CorpusIdentity:
    """Deterministic working identity; it is not a privacy pseudonym."""

    value: str


@dataclass(frozen=True, slots=True)
class EvidenceRef:
    conversation_id: str
    message_id: str

    @property
    def value(self) -> str:
        return f"evidence://{self.conversation_id}/{self.message_id}"


@dataclass(frozen=True, slots=True)
class PseudonymousIdentity:
    """Explicit placeholder: real pseudonymization is outside the public slice."""

    status: str = PSEUDONYMOUS_IDENTITY_STATUS

    def __post_init__(self) -> None:
        if self.status != PSEUDONYMOUS_IDENTITY_STATUS:
            raise ValueError("pseudonymous identity is not implemented")
