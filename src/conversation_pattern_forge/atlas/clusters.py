"""Exploratory deterministic grouping of ConversationCandidates."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from conversation_pattern_forge.atlas.candidates import ConversationCandidate
from conversation_pattern_forge.serialization import canonical_hash


CLUSTER_IS_PROVEN_PATTERN = False
COMPONENT_STATUS = "implemented_first_milestone"


@dataclass(frozen=True, slots=True)
class CandidateCluster:
    cluster_id: str
    candidate_ids: tuple[str, ...]
    shared_signals: tuple[str, ...]
    score: float
    cluster_policy_version: str
    pattern_claimed: bool
    cluster_hash: str

    def to_dict(self, *, include_hash: bool = True) -> dict[str, Any]:
        value = {
            "cluster_id": self.cluster_id,
            "candidate_ids": list(self.candidate_ids),
            "shared_signals": list(self.shared_signals),
            "score": self.score,
            "cluster_policy_version": self.cluster_policy_version,
            "pattern_claimed": self.pattern_claimed,
        }
        if include_hash:
            value["cluster_hash"] = self.cluster_hash
        return value


def cluster_by_shared_theme(
    candidates: tuple[ConversationCandidate, ...],
    *,
    policy_version: str,
    tie_breaker: str,
) -> CandidateCluster:
    if not candidates:
        raise ValueError("cannot cluster an empty candidate collection")
    ordered = tuple(sorted(candidates, key=lambda item: item.pseudonymous_conversation_id))
    theme_coverage = sum(bool(candidate.signals.theme_refs) for candidate in ordered) / len(ordered)
    candidate_ids = tuple(candidate.candidate_id for candidate in ordered)
    shared_signals = ("theme:video_media", f"tie_breaker:{tie_breaker}")
    base = {
        "cluster_id": "cluster-synthetic-video-media-v1",
        "candidate_ids": list(candidate_ids),
        "shared_signals": list(shared_signals),
        "score": round(theme_coverage, 6),
        "cluster_policy_version": policy_version,
        "pattern_claimed": False,
    }
    return CandidateCluster(
        cluster_id=base["cluster_id"],
        candidate_ids=candidate_ids,
        shared_signals=shared_signals,
        score=base["score"],
        cluster_policy_version=policy_version,
        pattern_claimed=False,
        cluster_hash=canonical_hash(base),
    )
