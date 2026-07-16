"""Deterministic RecurringPattern detection over pattern-independent occurrences."""

from __future__ import annotations

from dataclasses import dataclass
from importlib.metadata import version as package_version
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from conversation_pattern_forge.core.occurrences import ComparableOccurrence
from conversation_pattern_forge.serialization import canonical_hash


SCHEMA = "schemas/recurring_pattern.schema.json"
MINIMUM_DISTINCT_CONVERSATIONS = 2
COMPONENT_STATUS = "implemented_synthetic_third_milestone"
DETECTOR_VERSION = "recurring-pattern-detector/1.0.0"
SCIKIT_LEARN_VERSION = package_version("scikit-learn")
COMPARED_FEATURES = (
    "normalized_feature_tfidf_cosine",
    "shared_guided_gesture",
    "workflow_signal",
    "artifact_observed",
    "tool_observed",
    "assistant_corroboration_observed",
    "message_structure",
    "boundary_reasons",
)


@dataclass(frozen=True, slots=True)
class PairwiseComparison:
    left_occurrence_id: str
    right_occurrence_id: str
    left_conversation_id: str
    right_conversation_id: str
    component_scores: dict[str, float]
    shared_dimensions: tuple[str, ...]
    score: float
    qualifies: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "left_occurrence_id": self.left_occurrence_id,
            "right_occurrence_id": self.right_occurrence_id,
            "left_conversation_id": self.left_conversation_id,
            "right_conversation_id": self.right_conversation_id,
            "component_scores": self.component_scores,
            "shared_dimensions": list(self.shared_dimensions),
            "score": self.score,
            "qualifies": self.qualifies,
        }


@dataclass(frozen=True, slots=True)
class RecurringPattern:
    pattern_id: str
    occurrence_ids: tuple[str, ...]
    distinct_conversation_count: int
    compared_features: tuple[str, ...]
    weights: dict[str, Any]
    thresholds: dict[str, Any]
    detector_version: str
    input_hash: str

    def __post_init__(self) -> None:
        if len(self.occurrence_ids) < 2 or self.distinct_conversation_count < 2:
            raise ValueError("RecurringPattern requires at least two distinct conversations")
        if not self.input_hash.startswith("sha256:"):
            raise ValueError("RecurringPattern input_hash must be a namespaced SHA-256")

    def to_dict(self) -> dict[str, Any]:
        return {
            "pattern_id": self.pattern_id,
            "occurrence_ids": list(self.occurrence_ids),
            "distinct_conversation_count": self.distinct_conversation_count,
            "compared_features": list(self.compared_features),
            "weights": self.weights,
            "thresholds": self.thresholds,
            "detector_version": self.detector_version,
            "input_hash": self.input_hash,
        }


@dataclass(frozen=True, slots=True)
class PatternDetectionResult:
    patterns: tuple[RecurringPattern, ...]
    comparisons: tuple[PairwiseComparison, ...]
    eligible_occurrence_ids: tuple[str, ...]
    ineligible_reasons: dict[str, tuple[str, ...]]
    detector_input_hash: str


def _feature_document(occurrence: ComparableOccurrence) -> str:
    features = occurrence.normalized_features
    tokens = [f"gesture_{gesture}" for gesture in features["work_gesture_set"]]
    for name in (
        "workflow_signal",
        "artifact_observed",
        "tool_observed",
        "assistant_corroboration_observed",
    ):
        if features[name]:
            tokens.append(name)
    tokens.extend(
        (
            f"start_{features['boundary_start_reason']}",
            f"end_{features['boundary_end_reason']}",
            f"messages_{features['message_count']}",
            f"users_{features['user_message_count']}",
            f"assistants_{features['assistant_message_count']}",
        )
    )
    return " ".join(tokens)


def _eligibility_reasons(
    occurrence: ComparableOccurrence,
    eligibility: dict[str, bool],
) -> tuple[str, ...]:
    features = occurrence.normalized_features
    reasons = []
    if eligibility["require_workflow_signal"] and not features["workflow_signal"]:
        reasons.append("workflow_signal_required")
    if eligibility["exclude_unmapped"] and "unmapped" in features["work_gesture_set"]:
        reasons.append("unmapped_excluded")
    return tuple(reasons)


def _component_scores(
    left: ComparableOccurrence,
    right: ComparableOccurrence,
    tfidf_cosine: float,
    *,
    precision: int,
) -> dict[str, float]:
    left_features = left.normalized_features
    right_features = right.normalized_features
    guided_overlap = (
        set(left_features["work_gesture_set"])
        & set(right_features["work_gesture_set"])
        - {"unmapped"}
    )
    message_structure = all(
        left_features[name] == right_features[name]
        for name in ("message_count", "user_message_count", "assistant_message_count")
    )
    boundary_reasons = all(
        left_features[name] == right_features[name]
        for name in ("boundary_start_reason", "boundary_end_reason")
    )
    return {
        "normalized_feature_tfidf_cosine": round(tfidf_cosine, precision),
        "shared_guided_gesture": float(bool(guided_overlap)),
        "workflow_signal": float(left_features["workflow_signal"] and right_features["workflow_signal"]),
        "artifact_observed": float(left_features["artifact_observed"] and right_features["artifact_observed"]),
        "tool_observed": float(left_features["tool_observed"] and right_features["tool_observed"]),
        "assistant_corroboration_observed": float(
            left_features["assistant_corroboration_observed"]
            and right_features["assistant_corroboration_observed"]
        ),
        "message_structure": float(message_structure),
        "boundary_reasons": float(boundary_reasons),
    }


def _connected_components(
    occurrence_ids: tuple[str, ...],
    comparisons: tuple[PairwiseComparison, ...],
) -> tuple[tuple[str, ...], ...]:
    adjacency = {occurrence_id: set() for occurrence_id in occurrence_ids}
    for comparison in comparisons:
        if comparison.qualifies:
            adjacency[comparison.left_occurrence_id].add(comparison.right_occurrence_id)
            adjacency[comparison.right_occurrence_id].add(comparison.left_occurrence_id)
    components = []
    visited: set[str] = set()
    for occurrence_id in occurrence_ids:
        if occurrence_id in visited or not adjacency[occurrence_id]:
            continue
        pending = [occurrence_id]
        component: set[str] = set()
        while pending:
            current = pending.pop()
            if current in component:
                continue
            component.add(current)
            pending.extend(sorted(adjacency[current] - component, reverse=True))
        visited.update(component)
        components.append(tuple(sorted(component)))
    return tuple(sorted(components))


def detect_recurring_patterns(
    occurrences: tuple[ComparableOccurrence, ...],
    *,
    similarity_config: dict[str, Any],
    detection_policy: dict[str, Any],
) -> PatternDetectionResult:
    """Detect recurrence using versioned features, exact gates, and deterministic TF-IDF."""
    weights = similarity_config["weights"]
    if set(weights) != set(COMPARED_FEATURES) or round(sum(weights.values()), 9) != 1.0:
        raise ValueError("pattern similarity weights must cover all compared features and sum to 1")
    ordered = tuple(
        sorted(
            occurrences,
            key=lambda item: (item.pseudonymous_conversation_id, item.occurrence_id),
        )
    )
    ineligible_reasons = {
        item.occurrence_id: reasons
        for item in ordered
        if (reasons := _eligibility_reasons(item, similarity_config["eligibility"]))
    }
    eligible = tuple(item for item in ordered if item.occurrence_id not in ineligible_reasons)
    detector_input_hash = canonical_hash(
        {
            "occurrences": [item.to_dict() for item in ordered],
            "similarity_config": similarity_config,
            "detection_policy": detection_policy,
            "detector_version": DETECTOR_VERSION,
            "scikit_learn_version": SCIKIT_LEARN_VERSION,
        }
    )
    comparisons: list[PairwiseComparison] = []
    if len(eligible) >= 2:
        tfidf_config = similarity_config["tfidf"]
        matrix = TfidfVectorizer(**tfidf_config).fit_transform(
            [_feature_document(item) for item in eligible]
        )
        cosine_matrix = cosine_similarity(matrix)
        precision = similarity_config["score_precision"]
        for left_position, left in enumerate(eligible):
            for right_position in range(left_position + 1, len(eligible)):
                right = eligible[right_position]
                component_scores = _component_scores(
                    left,
                    right,
                    float(cosine_matrix[left_position, right_position]),
                    precision=precision,
                )
                score = round(
                    sum(weights[name] * component_scores[name] for name in COMPARED_FEATURES),
                    precision,
                )
                shared_dimensions = tuple(
                    name for name in COMPARED_FEATURES if component_scores[name] > 0
                )
                qualifies = (
                    left.pseudonymous_conversation_id != right.pseudonymous_conversation_id
                    and component_scores["shared_guided_gesture"] == 1.0
                    and len(shared_dimensions) >= detection_policy["minimum_shared_dimensions"]
                    and score >= detection_policy["pattern_similarity_threshold"]
                )
                comparisons.append(
                    PairwiseComparison(
                        left_occurrence_id=left.occurrence_id,
                        right_occurrence_id=right.occurrence_id,
                        left_conversation_id=left.pseudonymous_conversation_id,
                        right_conversation_id=right.pseudonymous_conversation_id,
                        component_scores=component_scores,
                        shared_dimensions=shared_dimensions,
                        score=score,
                        qualifies=qualifies,
                    )
                )
    comparison_tuple = tuple(comparisons)
    by_id = {item.occurrence_id: item for item in eligible}
    patterns = []
    for component in _connected_components(
        tuple(item.occurrence_id for item in eligible),
        comparison_tuple,
    ):
        conversation_ids = {by_id[item].pseudonymous_conversation_id for item in component}
        if len(conversation_ids) < detection_policy["minimum_distinct_conversations"]:
            continue
        supporting_pairs = [
            comparison.to_dict()
            for comparison in comparison_tuple
            if comparison.qualifies
            and comparison.left_occurrence_id in component
            and comparison.right_occurrence_id in component
        ]
        pattern_input_hash = canonical_hash(
            {
                "occurrences": [by_id[item].to_dict() for item in component],
                "similarity_config": similarity_config,
                "detection_policy": detection_policy,
                "detector_version": DETECTOR_VERSION,
                "scikit_learn_version": SCIKIT_LEARN_VERSION,
                "supporting_pairs": supporting_pairs,
            }
        )
        patterns.append(
            RecurringPattern(
                pattern_id=f"pattern-{pattern_input_hash.removeprefix('sha256:')[:12]}",
                occurrence_ids=component,
                distinct_conversation_count=len(conversation_ids),
                compared_features=COMPARED_FEATURES,
                weights={
                    "similarity_config_version": similarity_config["version"],
                    "feature_weights": weights,
                },
                thresholds={
                    "minimum_distinct_conversations": detection_policy["minimum_distinct_conversations"],
                    "minimum_shared_dimensions": detection_policy["minimum_shared_dimensions"],
                    "pattern_similarity_threshold": detection_policy["pattern_similarity_threshold"],
                    "shared_guided_gesture_required": True,
                    "score_precision": similarity_config["score_precision"],
                    "tie_breaker": detection_policy["tie_breaker"],
                    "supporting_pairs": supporting_pairs,
                },
                detector_version=DETECTOR_VERSION,
                input_hash=pattern_input_hash,
            )
        )
    return PatternDetectionResult(
        patterns=tuple(sorted(patterns, key=lambda item: item.pattern_id)),
        comparisons=comparison_tuple,
        eligible_occurrence_ids=tuple(item.occurrence_id for item in eligible),
        ineligible_reasons=ineligible_reasons,
        detector_input_hash=detector_input_hash,
    )
