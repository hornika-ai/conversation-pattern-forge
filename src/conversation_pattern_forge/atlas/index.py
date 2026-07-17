"""Offline lexical index for the synthetic Public Build Lane corpus."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from conversation_pattern_forge.serialization import canonical_hash
from conversation_pattern_forge.corpus.models import CorpusConversation


COMPONENT_STATUS = "implemented_first_milestone"
OFFLINE_AND_DETERMINISTIC_REQUIRED = True
INDEX_VERSION = "lexical-index/1.0.0"
TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:'[a-z0-9]+)?")


@dataclass(frozen=True, slots=True)
class CorpusMessage:
    message_ref: str
    role: str
    text: str

    def __post_init__(self) -> None:
        if self.role not in {"user", "assistant"}:
            raise ValueError(f"unsupported synthetic role: {self.role}")
        if not self.message_ref or not self.text.strip():
            raise ValueError("messages require a reference and non-empty text")

    def to_dict(self) -> dict[str, str]:
        return {"message_ref": self.message_ref, "role": self.role, "text": self.text}


@dataclass(frozen=True, slots=True)
class SyntheticConversation:
    conversation_id: str
    fixture_version: str
    source_class: str
    messages: tuple[CorpusMessage, ...]

    def __post_init__(self) -> None:
        if self.source_class != "synthetic":
            raise ValueError("Public milestone conversations must be synthetic")
        if not self.messages:
            raise ValueError("a synthetic conversation requires at least one message")
        refs = [message.message_ref for message in self.messages]
        if len(refs) != len(set(refs)):
            raise ValueError("message references must be unique within a conversation")

    def to_dict(self) -> dict[str, Any]:
        return {
            "conversation_id": self.conversation_id,
            "fixture_version": self.fixture_version,
            "source_class": self.source_class,
            "messages": [message.to_dict() for message in self.messages],
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "SyntheticConversation":
        return cls(
            conversation_id=value["conversation_id"],
            fixture_version=value["fixture_version"],
            source_class=value["source_class"],
            messages=tuple(CorpusMessage(**message) for message in value["messages"]),
        )


@dataclass(frozen=True, slots=True)
class LexicalIndex:
    index_version: str
    input_hash: str
    postings: dict[str, tuple[str, ...]]
    index_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "index_version": self.index_version,
            "input_hash": self.input_hash,
            "term_count": len(self.postings),
            "postings": {term: list(refs) for term, refs in sorted(self.postings.items())},
            "index_hash": self.index_hash,
        }


def tokenize(text: str) -> tuple[str, ...]:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return tuple(TOKEN_PATTERN.findall(normalized))


def load_synthetic_corpus(path: Path) -> tuple[SyntheticConversation, ...]:
    conversations = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            conversations.append(SyntheticConversation.from_dict(json.loads(line)))
    ordered = tuple(sorted(conversations, key=lambda item: item.conversation_id))
    if len({item.conversation_id for item in ordered}) != len(ordered):
        raise ValueError("synthetic conversation ids must be unique")
    return ordered


def build_lexical_index(
    conversations: tuple[SyntheticConversation, ...] | tuple[CorpusConversation, ...],
) -> LexicalIndex:
    """Build postings ordered by conversation, message position, and token position."""
    ordered_conversations = tuple(sorted(conversations, key=lambda item: item.conversation_id))
    input_hash = canonical_hash([conversation.to_dict() for conversation in ordered_conversations])
    mutable: dict[str, list[str]] = {}
    for conversation in ordered_conversations:
        for message_position, message in enumerate(conversation.messages):
            for token_position, token in enumerate(tokenize(message.text)):
                evidence_ref = (
                    f"{conversation.conversation_id}/{message.message_ref}"
                    f"#{message.role}:{message_position}:{token_position}"
                )
                mutable.setdefault(token, []).append(evidence_ref)
    postings = {term: tuple(refs) for term, refs in sorted(mutable.items())}
    index_hash = canonical_hash(
        {"index_version": INDEX_VERSION, "input_hash": input_hash, "postings": postings}
    )
    return LexicalIndex(INDEX_VERSION, input_hash, postings, index_hash)
