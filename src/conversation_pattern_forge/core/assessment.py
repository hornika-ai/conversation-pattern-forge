"""Versioned, offline PatternAssessment derived from normalized evidence."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from conversation_pattern_forge.core.occurrences import ComparableOccurrence
from conversation_pattern_forge.core.patterns import RecurringPattern
from conversation_pattern_forge.serialization import canonical_hash


SCHEMA = "schemas/pattern_assessment.schema.json"
PATTERN_AND_ASSESSMENT_ARE_DISTINCT = True
COMPONENT_STATUS = "implemented_synthetic_fourth_milestone"
ASSESSOR_VERSION = "deterministic-pattern-assessor/1.0.0"


class VersionedPatternAssessment(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    assessment_id: str
    assessment_version: int = Field(ge=1)
    pattern_id: str
    supporting_occurrence_ids: tuple[str, ...] = Field(min_length=2)
    primary_route: Literal["workflow", "non_workflow", "unknown"]
    assessment_facets: tuple[
        Literal["preference", "recurrent_friction", "tool_usage", "decision_heuristic"],
        ...,
    ]
    rationale: str
    uncertainties: tuple[str, ...]
    provider: Literal["openai_live", "captured_openai_replay", "synthetic_fixture"]
    model: str | None = None
    prompt_version: str
    schema_version: str
    parameters: dict[str, Any]
    structured_response: dict[str, Any]
    status: Literal["proposed", "superseded", "rejected", "approved"]

    @model_validator(mode="after")
    def validate_synthetic_provenance(self) -> "VersionedPatternAssessment":
        if self.provider == "synthetic_fixture" and self.model is not None:
            raise ValueError("synthetic_fixture assessments cannot claim a model")
        if len(set(self.supporting_occurrence_ids)) != len(self.supporting_occurrence_ids):
            raise ValueError("supporting occurrence ids must be unique")
        return self

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


def _shared_guided_gestures(
    occurrences: tuple[ComparableOccurrence, ...],
) -> tuple[str, ...]:
    gesture_sets = [
        set(item.normalized_features["work_gesture_set"]) - {"unmapped"}
        for item in occurrences
    ]
    if not gesture_sets:
        return ()
    return tuple(sorted(set.intersection(*gesture_sets)))


def _assessment_facets(
    occurrences: tuple[ComparableOccurrence, ...],
    shared_gestures: tuple[str, ...],
    rules: dict[str, Any],
) -> tuple[str, ...]:
    facets = []
    shared = set(shared_gestures)
    for facet, gestures in rules["facet_gesture_rules"].items():
        if shared & set(gestures):
            facets.append(facet)
    if rules["tool_usage_requires_all_supporting_occurrences"] and all(
        item.normalized_features["tool_observed"] for item in occurrences
    ):
        facets.append("tool_usage")
    return tuple(sorted(set(facets)))


def assess_pattern(
    pattern: RecurringPattern,
    occurrences_by_id: dict[str, ComparableOccurrence],
    *,
    rules: dict[str, Any],
) -> VersionedPatternAssessment:
    try:
        supporting = tuple(occurrences_by_id[item] for item in pattern.occurrence_ids)
    except KeyError as error:
        raise ValueError(f"missing supporting occurrence: {error.args[0]}") from error
    conversation_ids = {
        item.pseudonymous_conversation_id for item in supporting
    }
    if len(conversation_ids) != pattern.distinct_conversation_count:
        raise ValueError("pattern distinct-conversation count does not match occurrences")
    shared_gestures = _shared_guided_gestures(supporting)
    all_workflow = all(
        item.normalized_features["workflow_signal"] for item in supporting
    )
    requirements = rules["workflow_route_requires"]
    rule_checks = {
        "minimum_distinct_conversations": (
            len(conversation_ids) >= requirements["minimum_distinct_conversations"]
        ),
        "all_supporting_occurrences_workflow_signal": all_workflow,
        "minimum_shared_guided_gestures": (
            len(shared_gestures) >= requirements["minimum_shared_guided_gestures"]
        ),
    }
    primary_route = "workflow" if all(rule_checks.values()) else rules["default_route"]
    facets = _assessment_facets(supporting, shared_gestures, rules)
    input_hash = canonical_hash(
        {
            "pattern": pattern.to_dict(),
            "supporting_occurrences": [item.to_dict() for item in supporting],
            "assessment_rules": rules,
            "assessor_version": ASSESSOR_VERSION,
        }
    )
    shared_label = ", ".join(shared_gestures) if shared_gestures else "none"
    rationale = (
        f"Offline synthetic rules assessed {len(conversation_ids)} distinct conversations; "
        f"all workflow signals={str(all_workflow).lower()}; shared guided gestures={shared_label}."
    )
    return VersionedPatternAssessment(
        assessment_id=f"assessment-{pattern.pattern_id.removeprefix('pattern-')}-v1",
        assessment_version=1,
        pattern_id=pattern.pattern_id,
        supporting_occurrence_ids=pattern.occurrence_ids,
        primary_route=primary_route,
        assessment_facets=facets,
        rationale=rationale,
        uncertainties=(
            "Synthetic fixture corpus only; no generalization to personal or external conversations.",
            "Deterministic rule assessment; not an OpenAI response or captured replay.",
            "Proposed status only; no human review decision has been applied.",
        ),
        provider=rules["provider"],
        model=None,
        prompt_version=rules["prompt_version"],
        schema_version=rules["schema_version"],
        parameters={
            "assessment_rules_version": rules["version"],
            "assessor_version": ASSESSOR_VERSION,
            "mode": "offline_deterministic_rules",
            "provider_call_performed": False,
            "safe_demo_mode": True,
        },
        structured_response={
            "classification_basis": "normalized_synthetic_occurrence_features",
            "input_hash": input_hash,
            "supporting_distinct_conversation_count": len(conversation_ids),
            "all_supporting_occurrences_workflow_signal": all_workflow,
            "shared_guided_gestures": list(shared_gestures),
            "rule_checks": rule_checks,
            "provenance_statement": (
                "Synthetic deterministic fixture; no provider or model call was performed."
            ),
        },
        status="proposed",
    )
