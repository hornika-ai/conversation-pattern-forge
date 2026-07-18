"""Conditional WorkflowCandidate implementation boundary."""

from __future__ import annotations

from conversation_pattern_forge.core.assessment import VersionedPatternAssessment

SCHEMA = "schemas/workflow_candidate.schema.json"
REQUIRED_PRIMARY_ROUTE = "workflow"
COMPONENT_STATUS = "not_implemented"
LINEAGE_GUARD_STATUS = "implemented"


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
