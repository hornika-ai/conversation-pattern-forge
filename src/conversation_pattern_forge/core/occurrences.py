"""Pattern-independent normalization of message-bounded Episodes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from conversation_pattern_forge.core.episodes import Episode
from conversation_pattern_forge.serialization import canonical_hash


SCHEMA = "schemas/comparable_occurrence.schema.json"
PATTERN_INDEPENDENT = True
COMPONENT_STATUS = "implemented_synthetic_second_milestone"
NORMALIZATION_VERSION = "comparable-occurrence-normalizer/1.0.0"


@dataclass(frozen=True, slots=True)
class ComparableOccurrence:
    occurrence_id: str
    episode_id: str
    pseudonymous_conversation_id: str
    normalized_features: dict[str, Any]
    normalization_version: str
    input_hash: str

    def __post_init__(self) -> None:
        if not self.input_hash.startswith("sha256:"):
            raise ValueError("ComparableOccurrence input_hash must be a namespaced SHA-256")

    def to_dict(self) -> dict[str, Any]:
        return {
            "occurrence_id": self.occurrence_id,
            "episode_id": self.episode_id,
            "pseudonymous_conversation_id": self.pseudonymous_conversation_id,
            "normalized_features": self.normalized_features,
            "normalization_version": self.normalization_version,
            "input_hash": self.input_hash,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "ComparableOccurrence":
        return cls(
            occurrence_id=value["occurrence_id"],
            episode_id=value["episode_id"],
            pseudonymous_conversation_id=value["pseudonymous_conversation_id"],
            normalized_features=value["normalized_features"],
            normalization_version=value["normalization_version"],
            input_hash=value["input_hash"],
        )


def normalize_episode(episode: Episode) -> ComparableOccurrence:
    features = episode.observed_features
    normalized_features = {
        "work_gesture_set": sorted(set(features["work_gestures"])),
        "workflow_signal": bool(features["workflow_signal"]),
        "artifact_observed": bool(features["artifact_observed"]),
        "tool_observed": bool(features["tool_observed"]),
        "assistant_corroboration_observed": bool(features["assistant_corroboration_observed"]),
        "message_count": int(features["message_count"]),
        "user_message_count": int(features["user_message_count"]),
        "assistant_message_count": int(features["assistant_message_count"]),
        "boundary_start_reason": features["boundary_start_reason"],
        "boundary_end_reason": features["boundary_end_reason"],
    }
    input_hash = canonical_hash(
        {
            "episode": episode.to_dict(),
            "normalization_version": NORMALIZATION_VERSION,
        }
    )
    return ComparableOccurrence(
        occurrence_id=f"occurrence-{episode.episode_id.removeprefix('episode-')}",
        episode_id=episode.episode_id,
        pseudonymous_conversation_id=episode.pseudonymous_conversation_id,
        normalized_features=normalized_features,
        normalization_version=NORMALIZATION_VERSION,
        input_hash=input_hash,
    )


def normalize_episodes(episodes: tuple[Episode, ...]) -> tuple[ComparableOccurrence, ...]:
    return tuple(sorted((normalize_episode(episode) for episode in episodes), key=lambda item: item.occurrence_id))
