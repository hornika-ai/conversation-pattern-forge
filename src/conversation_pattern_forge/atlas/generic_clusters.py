"""Source-neutral exploratory clustering derived only from candidate signals."""

from __future__ import annotations

from conversation_pattern_forge.atlas.candidates import ConversationCandidate
from conversation_pattern_forge.atlas.clusters import CandidateCluster
from conversation_pattern_forge.serialization import canonical_hash


GENERIC_CLUSTER_POLICY_VERSION = "generic-candidate-clusters/1.0.0"


def _generic_features(candidate: ConversationCandidate) -> frozenset[str]:
    features: set[str] = set()
    if candidate.signals.human_intent_refs:
        features.add("human_intent")
    if candidate.signals.workflow_signal:
        features.add("workflow_signal")
    if candidate.signals.unmapped_refs:
        features.add("unmapped")
    if candidate.signals.theme_refs:
        features.add("theme_observed")
    if candidate.signals.artifact_refs:
        features.add("artifact_observed")
    if candidate.signals.tool_refs:
        features.add("tool_observed")
    for gesture in candidate.signals.work_gestures:
        features.add(f"gesture:{gesture}")
    return frozenset(features or {"no_guided_signal"})


def _cluster_key(candidate: ConversationCandidate) -> str:
    if candidate.signals.workflow_signal:
        return "workflow_signal"
    if candidate.signals.unmapped_refs:
        return "unmapped"
    if candidate.signals.human_intent_refs:
        return "human_intent_without_workflow_signal"
    if candidate.signals.theme_refs:
        return "theme_without_human_intent"
    return "other_observed_signal"


def cluster_candidates(
    candidates: tuple[ConversationCandidate, ...],
    *,
    policy_version: str = GENERIC_CLUSTER_POLICY_VERSION,
    tie_breaker: str,
) -> tuple[CandidateCluster, ...]:
    """Group every candidate by derived signal state; never claim a pattern."""
    if not candidates:
        raise ValueError("cannot cluster an empty candidate collection")
    ranked = {candidate.candidate_id: position for position, candidate in enumerate(candidates)}
    groups: dict[str, list[ConversationCandidate]] = {}
    for candidate in candidates:
        groups.setdefault(_cluster_key(candidate), []).append(candidate)

    clusters: list[CandidateCluster] = []
    for group_key, members in sorted(groups.items()):
        ordered = tuple(sorted(members, key=lambda item: ranked[item.candidate_id]))
        shared = set(_generic_features(ordered[0]))
        for candidate in ordered[1:]:
            shared.intersection_update(_generic_features(candidate))
        shared_signals = tuple(sorted(shared)) + (f"tie_breaker:{tie_breaker}",)
        candidate_ids = tuple(candidate.candidate_id for candidate in ordered)
        seed = {
            "group_key": group_key,
            "candidate_ids": list(candidate_ids),
            "shared_signals": list(shared_signals),
            "policy_version": policy_version,
        }
        cluster_id = f"cluster-{canonical_hash(seed).removeprefix('sha256:')[:16]}"
        base = {
            "cluster_id": cluster_id,
            "candidate_ids": list(candidate_ids),
            "shared_signals": list(shared_signals),
            "score": round(sum(item.score for item in ordered) / len(ordered), 6),
            "cluster_policy_version": policy_version,
            "pattern_claimed": False,
        }
        clusters.append(
            CandidateCluster(
                cluster_id=cluster_id,
                candidate_ids=candidate_ids,
                shared_signals=shared_signals,
                score=base["score"],
                cluster_policy_version=policy_version,
                pattern_claimed=False,
                cluster_hash=canonical_hash(base),
            )
        )
    return tuple(sorted(clusters, key=lambda item: (-item.score, item.cluster_id)))
