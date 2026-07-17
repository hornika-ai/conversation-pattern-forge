"""Generic, immutable conversation records with explicit source provenance."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from conversation_pattern_forge.corpus.identity import EvidenceRef, SourceIdentity
from conversation_pattern_forge.serialization import canonical_hash


CORPUS_MODEL_VERSION = "generic-corpus/1.0.0"


@dataclass(frozen=True, slots=True)
class CorpusAssetObservation:
    observation_id: str
    conversation_id: str
    message_id: str | None
    asset_status: str
    file_role: str
    provenance_status: str
    origin_classification: str
    origin_confidence: str
    source_reference: dict[str, Any]

    @property
    def opaque_reference_hash(self) -> str:
        return canonical_hash(self.source_reference)

    def to_dict(self) -> dict[str, Any]:
        return {
            "observation_id": self.observation_id,
            "conversation_id": self.conversation_id,
            "message_id": self.message_id,
            "asset_status": self.asset_status,
            "file_role": self.file_role,
            "provenance_status": self.provenance_status,
            "origin_classification": self.origin_classification,
            "origin_confidence": self.origin_confidence,
            "opaque_reference_hash": self.opaque_reference_hash,
        }


@dataclass(frozen=True, slots=True)
class CorpusMessage:
    message_id: str
    conversation_id: str
    role: str | None
    content: str
    position: int
    created_at: str | None = None
    updated_at: str | None = None
    node_id: str | None = None
    parent_id: str | None = None
    child_ids: tuple[str, ...] = ()
    content_type: str | None = None
    non_text_parts: tuple[Any, ...] = ()
    raw_metadata: dict[str, Any] | None = None
    source_identity: SourceIdentity | None = None

    def __post_init__(self) -> None:
        if not self.message_id or not self.conversation_id:
            raise ValueError("message and conversation ids must be non-empty")
        if self.role is not None and not isinstance(self.role, str):
            raise ValueError("message role must be a string or null")
        if not isinstance(self.content, str):
            raise ValueError("message content must be a string")
        if isinstance(self.position, bool) or self.position < 0:
            raise ValueError("message position must be a non-negative integer")

    @property
    def message_ref(self) -> str:
        """Compatibility alias for the historical synthetic Atlas model."""
        return self.message_id

    @property
    def text(self) -> str:
        """Compatibility alias for the historical synthetic Atlas model."""
        return self.content

    @property
    def evidence_ref(self) -> str:
        return EvidenceRef(self.conversation_id, self.message_id).value

    @property
    def opaque_evidence_hash(self) -> str:
        return canonical_hash(
            {
                "non_text_parts": self.non_text_parts,
                "raw_metadata": self.raw_metadata or {},
            }
        )

    def to_dict(self) -> dict[str, Any]:
        value: dict[str, Any] = {
            "message_id": self.message_id,
            "conversation_id": self.conversation_id,
            "role": self.role,
            "content": self.content,
            "position": self.position,
        }
        if self.created_at is not None:
            value["created_at"] = self.created_at
        if self.node_id is not None:
            value.update(
                {
                    "source_node_present": True,
                    "parent_id": self.parent_id,
                    "child_ids": list(self.child_ids),
                    "content_type": self.content_type,
                    "updated_at": self.updated_at,
                    "opaque_evidence_hash": self.opaque_evidence_hash,
                    "source_message_identity_kind": (
                        "message_id"
                        if self.source_identity and self.source_identity.message_id is not None
                        else "node_id"
                    ),
                }
            )
        return value


@dataclass(frozen=True, slots=True)
class CorpusConversation:
    conversation_id: str
    position: int
    source_class: str
    messages: tuple[CorpusMessage, ...]
    created_at: str | None = None
    updated_at: str | None = None
    declared_message_count: int | None = None
    has_warnings: bool = False
    asset_observations: tuple[CorpusAssetObservation, ...] = ()
    source_identity: SourceIdentity | None = None

    def __post_init__(self) -> None:
        if not self.conversation_id:
            raise ValueError("conversation id must be non-empty")
        if not self.source_class:
            raise ValueError("source class must be explicit")
        if isinstance(self.position, bool) or self.position < 0:
            raise ValueError("conversation position must be a non-negative integer")
        message_ids = [message.message_id for message in self.messages]
        if len(message_ids) != len(set(message_ids)):
            raise ValueError("message ids must be unique within a conversation")
        if any(message.conversation_id != self.conversation_id for message in self.messages):
            raise ValueError("every message must reference its containing conversation")
        positions = [message.position for message in self.messages]
        if positions != list(range(len(positions))):
            raise ValueError("message positions must be contiguous and start at zero")
        if self.declared_message_count is not None and self.declared_message_count != len(
            self.messages
        ):
            raise ValueError("declared message count must match normalized messages")
        if any(item.conversation_id != self.conversation_id for item in self.asset_observations):
            raise ValueError("asset observations must belong to their containing conversation")

    def to_dict(self) -> dict[str, Any]:
        value: dict[str, Any] = {
            "conversation_id": self.conversation_id,
            "position": self.position,
            "source_class": self.source_class,
            "messages": [message.to_dict() for message in self.messages],
        }
        if self.created_at is not None:
            value["created_at"] = self.created_at
        if self.source_identity is not None:
            value.update(
                {
                    "updated_at": self.updated_at,
                    "declared_message_count": self.declared_message_count,
                    "has_warnings": self.has_warnings,
                    "asset_observations": [
                        item.to_dict() for item in self.asset_observations
                    ],
                    "identity_kind": "corpus_identity_not_pseudonymous",
                }
            )
        return value


@dataclass(frozen=True, slots=True)
class CorpusPack:
    pack_id: str
    pack_schema: str
    contract_version: str
    source_class: str
    conversations: tuple[CorpusConversation, ...]
    source_hash: str

    def __post_init__(self) -> None:
        if not self.pack_id or not self.pack_schema or not self.contract_version:
            raise ValueError("pack id, schema, and contract version are required")
        if not self.source_class:
            raise ValueError("pack source class must be explicit")
        conversation_ids = [item.conversation_id for item in self.conversations]
        if len(conversation_ids) != len(set(conversation_ids)):
            raise ValueError("conversation ids must be unique within a pack")
        positions = [item.position for item in self.conversations]
        if positions != list(range(len(positions))):
            raise ValueError("conversation positions must be contiguous and start at zero")
        if any(item.source_class != self.source_class for item in self.conversations):
            raise ValueError("conversation and pack source classes must match")
        if not self.source_hash.startswith("sha256:"):
            raise ValueError("pack source hash must be a namespaced SHA-256 value")

    @property
    def message_count(self) -> int:
        return sum(len(item.messages) for item in self.conversations)

    @property
    def asset_observation_count(self) -> int:
        return sum(len(item.asset_observations) for item in self.conversations)

    @property
    def content_hash(self) -> str:
        return canonical_hash([item.to_dict() for item in self.conversations])

    def to_dict(self) -> dict[str, Any]:
        return {
            "pack_id": self.pack_id,
            "pack_schema": self.pack_schema,
            "contract_version": self.contract_version,
            "source_class": self.source_class,
            "conversation_count": len(self.conversations),
            "message_count": self.message_count,
            "source_hash": self.source_hash,
            "corpus_model_version": CORPUS_MODEL_VERSION,
        }
