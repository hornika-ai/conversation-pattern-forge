"""Conditional, deterministic WorkflowCandidate proposal derivation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from conversation_pattern_forge.core.assessment import VersionedPatternAssessment
from conversation_pattern_forge.core.occurrences import ComparableOccurrence
from conversation_pattern_forge.core.patterns import RecurringPattern
from conversation_pattern_forge.serialization import canonical_hash


SCHEMA = "schemas/workflow_candidate.schema.json"
REQUIRED_PRIMARY_ROUTE = "workflow"
COMPONENT_STATUS = "implemented_synthetic_corpus_discovery"
LINEAGE_GUARD_STATUS = "implemented"
DERIVATION_VERSION = "deterministic-workflow-deriver/1.0.0"


def require_pattern_assessment_lineage(source: object) -> VersionedPatternAssessment:
    """Reject Atlas candidates and review states as WorkflowCandidate inputs."""
    if not isinstance(source, VersionedPatternAssessment):
        raise ValueError(
            "WorkflowCandidate requires VersionedPatternAssessment lineage; "
            "a selected conversation must first pass CorpusApproval, FrozenEvidenceSlice, "
            "Episode, ComparableOccurrence, RecurringPattern, and PatternAssessment"
        )
    if source.primary_route != REQUIRED_PRIMARY_ROUTE:
        raise ValueError("WorkflowCandidate requires a workflow-routed PatternAssessment")
    return source


class WorkflowStep(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    step_id: str
    sequence: int = Field(ge=1)
    action: str
    description: str
    input_refs: tuple[str, ...] = Field(min_length=1)
    output_refs: tuple[str, ...] = Field(min_length=1)
    evidence_occurrence_ids: tuple[str, ...] = Field(min_length=2)
    execution_mode: Literal["proposal_only"] = "proposal_only"
    step_source: Literal["configured_gesture_template"] = "configured_gesture_template"


class WorkflowCandidate(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    workflow_id: str
    version: int = Field(ge=1)
    assessment_id: str
    assessment_version: int = Field(ge=1)
    source_pattern_id: str
    supporting_occurrence_ids: tuple[str, ...] = Field(min_length=2)
    derivation_version: str
    input_hash: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")
    steps: tuple[WorkflowStep, ...] = Field(min_length=1)
    inputs: tuple[str, ...] = Field(min_length=1)
    outputs: tuple[str, ...] = Field(min_length=1)
    constraints: tuple[str, ...] = Field(min_length=1)
    status: Literal["proposed", "invalidated", "rejected", "approved"]

    @model_validator(mode="after")
    def validate_lineage_and_steps(self) -> "WorkflowCandidate":
        if len(set(self.supporting_occurrence_ids)) != len(self.supporting_occurrence_ids):
            raise ValueError("supporting occurrence ids must be unique")
        for label, values in (
            ("workflow inputs", self.inputs),
            ("workflow outputs", self.outputs),
            ("workflow constraints", self.constraints),
        ):
            if len(set(values)) != len(values):
                raise ValueError(f"{label} must be unique")
        if [step.sequence for step in self.steps] != list(range(1, len(self.steps) + 1)):
            raise ValueError("workflow step sequences must be contiguous and ordered")
        if len({step.step_id for step in self.steps}) != len(self.steps):
            raise ValueError("workflow step ids must be unique")
        supporting = set(self.supporting_occurrence_ids)
        for step in self.steps:
            if len(set(step.input_refs)) != len(step.input_refs):
                raise ValueError("step input refs must be unique")
            if len(set(step.output_refs)) != len(step.output_refs):
                raise ValueError("step output refs must be unique")
            if set(step.evidence_occurrence_ids) != supporting:
                raise ValueError("every step must retain exact supporting-occurrence lineage")
            if not set(step.input_refs).issubset(self.inputs):
                raise ValueError("step input refs must be declared workflow inputs")
            if not set(step.output_refs).issubset(self.outputs):
                raise ValueError("step output refs must be declared workflow outputs")
        return self

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


@dataclass(frozen=True, slots=True)
class WorkflowDerivationResult:
    assessment_id: str
    candidate: WorkflowCandidate | None
    eligibility_checks: dict[str, bool]
    ineligible_reasons: tuple[str, ...]
    input_hash: str

    def report(self) -> dict[str, Any]:
        return {
            "assessment_id": self.assessment_id,
            "candidate_id": self.candidate.workflow_id if self.candidate else None,
            "eligible": self.candidate is not None,
            "eligibility_checks": self.eligibility_checks,
            "ineligible_reasons": list(self.ineligible_reasons),
            "input_hash": self.input_hash,
            "step_content_source": "configured_gesture_templates",
        }


def _unique_in_order(values: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(values))


def _actual_shared_gestures(
    occurrences: tuple[ComparableOccurrence, ...],
) -> tuple[str, ...]:
    if not occurrences:
        return ()
    gesture_sets = [
        set(item.normalized_features["work_gesture_set"]) - {"unmapped"}
        for item in occurrences
    ]
    return tuple(sorted(set.intersection(*gesture_sets)))


def _ordered_gestures(
    gestures: tuple[str, ...], rules: dict[str, Any]
) -> tuple[str, ...]:
    configured_order = {
        gesture: position for position, gesture in enumerate(rules["gesture_order"])
    }
    fallback = len(configured_order)
    return tuple(
        sorted(gestures, key=lambda item: (configured_order.get(item, fallback), item))
    )


def derive_workflow_candidate(
    assessment: VersionedPatternAssessment,
    pattern: RecurringPattern,
    occurrences_by_id: dict[str, ComparableOccurrence],
    *,
    rules: dict[str, Any],
) -> WorkflowDerivationResult:
    """Derive a configured proposal only when exact Core lineage is satisfied."""
    supporting = tuple(
        occurrences_by_id[item]
        for item in assessment.supporting_occurrence_ids
        if item in occurrences_by_id
    )
    declared_shared_value = assessment.structured_response.get(
        "shared_guided_gestures", []
    )
    declared_shared = tuple(sorted(set(declared_shared_value)))
    actual_shared = _actual_shared_gestures(supporting)
    templates = rules["gesture_templates"]
    distinct_conversations = {
        item.pseudonymous_conversation_id for item in supporting
    }
    checks = {
        "route_is_workflow": assessment.primary_route == REQUIRED_PRIMARY_ROUTE,
        "assessment_status_eligible": assessment.status in rules["eligible_assessment_statuses"],
        "assessment_matches_pattern": assessment.pattern_id == pattern.pattern_id,
        "assessment_occurrences_match_pattern": (
            assessment.supporting_occurrence_ids == pattern.occurrence_ids
        ),
        "minimum_supporting_occurrences": (
            len(assessment.supporting_occurrence_ids)
            >= rules["minimum_supporting_occurrences"]
        ),
        "minimum_distinct_conversations": (
            len(distinct_conversations) >= rules["minimum_distinct_conversations"]
        ),
        "all_supporting_occurrences_resolved": (
            len(supporting) == len(assessment.supporting_occurrence_ids)
        ),
        "all_supporting_occurrences_workflow_signal": (
            not rules["require_all_supporting_occurrences_workflow_signal"]
            or (
                bool(supporting)
                and all(item.normalized_features["workflow_signal"] for item in supporting)
            )
        ),
        "shared_gestures_match_occurrence_intersection": declared_shared == actual_shared,
        "minimum_shared_guided_gestures": (
            len(declared_shared) >= rules["minimum_shared_guided_gestures"]
        ),
        "all_shared_gestures_templated": (
            bool(declared_shared)
            and all(gesture in templates for gesture in declared_shared)
        ),
    }
    input_hash = canonical_hash(
        {
            "assessment": assessment.to_dict(),
            "pattern": pattern.to_dict(),
            "supporting_occurrences": [item.to_dict() for item in supporting],
            "workflow_derivation_rules": rules,
            "derivation_version": DERIVATION_VERSION,
        }
    )
    ineligible_reasons = tuple(name for name, passed in checks.items() if not passed)
    if ineligible_reasons:
        return WorkflowDerivationResult(
            assessment.assessment_id, None, checks, ineligible_reasons, input_hash
        )

    steps: list[WorkflowStep] = []
    inputs: list[str] = []
    outputs: list[str] = []
    constraints = list(rules["base_constraints"])
    for sequence, gesture in enumerate(_ordered_gestures(declared_shared, rules), start=1):
        template = templates[gesture]
        step_inputs = tuple(template["inputs"])
        step_outputs = tuple(template["outputs"])
        inputs.extend(step_inputs)
        outputs.extend(step_outputs)
        constraints.extend(template["constraints"])
        steps.append(
            WorkflowStep(
                step_id=f"step-{sequence:02d}-{gesture.replace('_', '-')}",
                sequence=sequence,
                action=template["action"],
                description=template["description"],
                input_refs=step_inputs,
                output_refs=step_outputs,
                evidence_occurrence_ids=assessment.supporting_occurrence_ids,
            )
        )
    candidate = WorkflowCandidate(
        workflow_id=f"workflow-{input_hash.removeprefix('sha256:')[:12]}",
        version=1,
        assessment_id=assessment.assessment_id,
        assessment_version=assessment.assessment_version,
        source_pattern_id=assessment.pattern_id,
        supporting_occurrence_ids=assessment.supporting_occurrence_ids,
        derivation_version=DERIVATION_VERSION,
        input_hash=input_hash,
        steps=tuple(steps),
        inputs=_unique_in_order(inputs),
        outputs=_unique_in_order(outputs),
        constraints=_unique_in_order(constraints),
        status="proposed",
    )
    return WorkflowDerivationResult(assessment.assessment_id, candidate, checks, (), input_hash)
