"""Deterministic, message-bounded Episode extraction from a frozen slice."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from conversation_pattern_forge.atlas.index import (
    CorpusMessage as LegacyCorpusMessage,
    SyntheticConversation,
)
from conversation_pattern_forge.atlas.signals import extract_signals
from conversation_pattern_forge.corpus.models import (
    CorpusConversation,
    CorpusMessage,
)
from conversation_pattern_forge.privacy.frozen_slice import FrozenEvidenceSlice
from conversation_pattern_forge.serialization import canonical_hash


SCHEMA = "schemas/episode.schema.json"
MESSAGE_BOUNDS_MUST_BE_RESOLVABLE = True
COMPONENT_STATUS = "implemented_synthetic_second_milestone"
EPISODE_EXTRACTOR_VERSION = "message-bounded-episodes/1.0.0"


@dataclass(frozen=True, slots=True)
class Episode:
    episode_id: str
    pseudonymous_conversation_id: str
    start_message_ref: str
    end_message_ref: str
    message_refs: tuple[str, ...]
    observed_features: dict[str, Any]
    extractor_version: str
    input_hash: str

    def __post_init__(self) -> None:
        if not self.message_refs:
            raise ValueError("Episode requires at least one resolvable message reference")
        if self.start_message_ref != self.message_refs[0] or self.end_message_ref != self.message_refs[-1]:
            raise ValueError("Episode bounds must match the first and last message references")
        if not self.input_hash.startswith("sha256:"):
            raise ValueError("Episode input_hash must be a namespaced SHA-256")

    def to_dict(self) -> dict[str, Any]:
        return {
            "episode_id": self.episode_id,
            "pseudonymous_conversation_id": self.pseudonymous_conversation_id,
            "start_message_ref": self.start_message_ref,
            "end_message_ref": self.end_message_ref,
            "message_refs": list(self.message_refs),
            "observed_features": self.observed_features,
            "extractor_version": self.extractor_version,
            "input_hash": self.input_hash,
        }


EpisodeConversation = SyntheticConversation | CorpusConversation
EpisodeMessage = LegacyCorpusMessage | CorpusMessage


def _generic_message(value: dict[str, Any]) -> CorpusMessage:
    """Rehydrate only the public normalized message surface needed by Core."""
    return CorpusMessage(
        message_id=value["message_id"],
        conversation_id=value["conversation_id"],
        role=value.get("role"),
        content=value.get("content", ""),
        position=value["position"],
        created_at=value.get("created_at"),
        updated_at=value.get("updated_at"),
        parent_id=value.get("parent_id"),
        child_ids=tuple(value.get("child_ids", ())),
        content_type=value.get("content_type"),
    )


def _conversation_from_record(record: dict[str, Any]) -> EpisodeConversation:
    """Accept the current normalized corpus contract and the historical fixture."""
    messages = record.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ValueError("frozen evidence record requires normalized messages")
    if all(
        isinstance(message, dict)
        and {"message_id", "conversation_id", "role", "content", "position"}.issubset(
            message
        )
        for message in messages
    ):
        conversation_id = record["pseudonymous_conversation_id"]
        conversation = CorpusConversation(
            conversation_id=conversation_id,
            position=0,
            source_class=record["source_class"],
            messages=tuple(_generic_message(message) for message in messages),
        )
        if any(
            message.conversation_id != conversation_id
            for message in conversation.messages
        ):
            raise ValueError("frozen evidence message belongs to another conversation")
        return conversation
    if all(
        isinstance(message, dict)
        and {"message_ref", "role", "text"}.issubset(message)
        for message in messages
    ):
        return SyntheticConversation(
            conversation_id=record["pseudonymous_conversation_id"],
            fixture_version=record["fixture_version"],
            source_class=record["source_class"],
            messages=tuple(LegacyCorpusMessage(**message) for message in messages),
        )
    raise ValueError("frozen evidence messages use an unsupported mixed contract")


def _message_ref(message: EpisodeMessage) -> str:
    if isinstance(message, CorpusMessage):
        return message.evidence_ref
    return message.message_ref


def _segment_conversation(
    conversation: EpisodeConversation,
    messages: tuple[EpisodeMessage, ...],
) -> EpisodeConversation:
    if isinstance(conversation, CorpusConversation):
        normalized = tuple(
            replace(message, position=position)
            for position, message in enumerate(messages)
            if isinstance(message, CorpusMessage)
        )
        if len(normalized) != len(messages):
            raise ValueError("generic episode segment contains a legacy message")
        return CorpusConversation(
            conversation_id=conversation.conversation_id,
            position=0,
            source_class=conversation.source_class,
            messages=normalized,
        )
    legacy = tuple(
        message for message in messages if isinstance(message, LegacyCorpusMessage)
    )
    if len(legacy) != len(messages):
        raise ValueError("legacy episode segment contains a generic message")
    return SyntheticConversation(
        conversation_id=conversation.conversation_id,
        fixture_version=conversation.fixture_version,
        source_class=conversation.source_class,
        messages=legacy,
    )


def _episode_from_messages(
    record: dict[str, Any],
    conversation: EpisodeConversation,
    messages: tuple[EpisodeMessage, ...],
    *,
    ordinal: int,
    end_reason: str,
    segmentation_version: str,
) -> Episode:
    conversation_id = record["pseudonymous_conversation_id"]
    segment = _segment_conversation(conversation, messages)
    signals = extract_signals(segment)
    refs = tuple(_message_ref(message) for message in messages)
    observed_features = {
        "boundary_start_reason": "explicit_user_intent",
        "boundary_end_reason": end_reason,
        "message_count": len(messages),
        "user_message_count": sum(message.role == "user" for message in messages),
        "assistant_message_count": sum(message.role == "assistant" for message in messages),
        "work_gestures": sorted(signals.work_gestures),
        "workflow_signal": signals.workflow_signal,
        "artifact_observed": bool(signals.artifact_refs),
        "tool_observed": bool(signals.tool_refs),
        "assistant_corroboration_observed": bool(signals.assistant_corroboration_refs),
    }
    input_hash = canonical_hash(
        {
            "record_hash": record["record_hash"],
            "segmentation_version": segmentation_version,
            "message_refs": refs,
            "start_message_ref": refs[0],
            "end_message_ref": refs[-1],
        }
    )
    return Episode(
        episode_id=f"episode-{conversation_id}-{ordinal:03d}",
        pseudonymous_conversation_id=conversation_id,
        start_message_ref=refs[0],
        end_message_ref=refs[-1],
        message_refs=refs,
        observed_features=observed_features,
        extractor_version=EPISODE_EXTRACTOR_VERSION,
        input_hash=input_hash,
    )


def extract_episodes(
    frozen_slice: FrozenEvidenceSlice,
    *,
    segmentation_version: str,
) -> tuple[Episode, ...]:
    """Split each record at explicit user-intent messages; ignore context-only records."""
    episodes: list[Episode] = []
    for record in sorted(
        frozen_slice.records,
        key=lambda item: item["pseudonymous_conversation_id"],
    ):
        conversation = _conversation_from_record(record)
        intent_refs = set(extract_signals(conversation).human_intent_refs)
        start_positions = [
            position
            for position, message in enumerate(conversation.messages)
            if (
                message.evidence_ref
                if isinstance(message, CorpusMessage)
                else f"{conversation.conversation_id}/{message.message_ref}"
            )
            in intent_refs
        ]
        for ordinal, start in enumerate(start_positions, start=1):
            next_start = start_positions[ordinal] if ordinal < len(start_positions) else len(conversation.messages)
            messages = conversation.messages[start:next_start]
            end_reason = "new_distinct_user_intent" if ordinal < len(start_positions) else "conversation_end"
            episodes.append(
                _episode_from_messages(
                    record,
                    conversation,
                    messages,
                    ordinal=ordinal,
                    end_reason=end_reason,
                    segmentation_version=segmentation_version,
                )
            )
    return tuple(sorted(episodes, key=lambda item: item.episode_id))
