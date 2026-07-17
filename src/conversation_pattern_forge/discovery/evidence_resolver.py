"""Exact resolution of candidate evidence references to source messages."""

from __future__ import annotations

from conversation_pattern_forge.corpus.models import CorpusMessage, CorpusPack


class EvidenceResolutionError(LookupError):
    """Raised unless an evidence reference identifies exactly one message."""


def resolve_evidence_ref(pack: CorpusPack, evidence_ref: str) -> CorpusMessage:
    matches = [
        message
        for conversation in pack.conversations
        for message in conversation.messages
        if message.evidence_ref == evidence_ref
    ]
    if len(matches) != 1:
        raise EvidenceResolutionError(
            f"evidence reference must resolve exactly once; matches={len(matches)}"
        )
    return matches[0]
