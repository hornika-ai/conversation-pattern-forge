"""Pure immutable display projection for the public corpus-wide demo."""

from __future__ import annotations

from dataclasses import dataclass

from conversation_pattern_forge.corpus_discovery_pipeline import CorpusDiscoveryResult


@dataclass(frozen=True, slots=True)
class DisplayEvidence:
    occurrence_id: str
    conversation_id: str
    message_refs: tuple[str, ...]
    excerpts: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DisplayPattern:
    pattern_id: str
    occurrence_ids: tuple[str, ...]
    distinct_conversation_count: int
    evidence: tuple[DisplayEvidence, ...]


@dataclass(frozen=True, slots=True)
class DisplayAssessment:
    assessment_id: str
    pattern_id: str
    route: str
    rationale: str
    uncertainties: tuple[str, ...]
    status: str
    approval_label: str


@dataclass(frozen=True, slots=True)
class DisplayWorkflowStep:
    step_id: str
    action: str
    description: str
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    constraints: tuple[str, ...]
    evidence_occurrence_ids: tuple[str, ...]
    execution_mode: str
    source: str


@dataclass(frozen=True, slots=True)
class DisplayWorkflow:
    workflow_id: str
    assessment_id: str
    pattern_id: str
    status: str
    approval_label: str
    steps: tuple[DisplayWorkflowStep, ...]


@dataclass(frozen=True, slots=True)
class DemoViewModel:
    banners: tuple[str, ...]
    counters: tuple[tuple[str, int], ...]
    approval_id: str
    approval_scope: str
    retained_conversation_ids: tuple[str, ...]
    diagnostic_candidate_ids: tuple[str, ...]
    diagnostic_cluster_ids: tuple[str, ...]
    patterns: tuple[DisplayPattern, ...]
    assessments: tuple[DisplayAssessment, ...]
    workflows: tuple[DisplayWorkflow, ...]
    versions: tuple[tuple[str, str], ...]
    hashes: tuple[tuple[str, str], ...]
    statuses: tuple[tuple[str, str], ...]
    empty_states: tuple[tuple[str, str], ...]


def build_demo_view_model(result: CorpusDiscoveryResult) -> DemoViewModel:
    """Project one completed public run without I/O or new derivation."""
    messages_by_ref: dict[str, str] = {}
    for record in result.frozen_slice.records:
        for ref, message in zip(record["evidence_refs"], record["messages"], strict=True):
            role = message.get("role") or "unknown"
            content = message.get("content", "")
            messages_by_ref[ref] = f"{role}: {content}"

    episodes = {item.episode_id: item for item in result.episodes}
    occurrences = {item.occurrence_id: item for item in result.occurrences}
    patterns = []
    for pattern in result.detection.patterns:
        evidence = []
        for occurrence_id in pattern.occurrence_ids:
            occurrence = occurrences[occurrence_id]
            episode = episodes[occurrence.episode_id]
            evidence.append(
                DisplayEvidence(
                    occurrence_id=occurrence_id,
                    conversation_id=occurrence.pseudonymous_conversation_id,
                    message_refs=episode.message_refs,
                    excerpts=tuple(messages_by_ref[ref] for ref in episode.message_refs),
                )
            )
        patterns.append(
            DisplayPattern(
                pattern_id=pattern.pattern_id,
                occurrence_ids=pattern.occurrence_ids,
                distinct_conversation_count=pattern.distinct_conversation_count,
                evidence=tuple(evidence),
            )
        )

    assessments = tuple(
        DisplayAssessment(
            assessment_id=item.assessment_id,
            pattern_id=item.pattern_id,
            route=item.primary_route,
            rationale=item.rationale,
            uncertainties=item.uncertainties,
            status=item.status,
            approval_label="not approved",
        )
        for item in result.assessments
    )
    workflows = tuple(
        DisplayWorkflow(
            workflow_id=item.workflow_id,
            assessment_id=item.assessment_id,
            pattern_id=item.source_pattern_id,
            status=item.status,
            approval_label="not approved",
            steps=tuple(
                DisplayWorkflowStep(
                    step_id=step.step_id,
                    action=step.action,
                    description=step.description,
                    inputs=step.input_refs,
                    outputs=step.output_refs,
                    constraints=tuple(
                        constraint
                        for constraint in item.constraints
                        if constraint not in step.input_refs and constraint not in step.output_refs
                    ),
                    evidence_occurrence_ids=step.evidence_occurrence_ids,
                    execution_mode=step.execution_mode,
                    source=step.step_source,
                )
                for step in item.steps
            ),
        )
        for item in result.workflows
    )
    summary = result.summary()
    counts = summary["counts"]
    return DemoViewModel(
        banners=("synthetic fixture", "deterministic", "safe demo", "no provider"),
        counters=(
            ("Frozen conversations", counts["frozen_records"]),
            ("Episodes", counts["episodes"]),
            ("ComparableOccurrences", counts["occurrences"]),
            ("RecurringPatterns", counts["patterns"]),
            ("PatternAssessments", counts["assessments"]),
            ("WorkflowCandidates", counts["workflow_candidates"]),
        ),
        approval_id=result.approval.approval_id,
        approval_scope=result.approval.scope,
        retained_conversation_ids=tuple(
            record["pseudonymous_conversation_id"] for record in result.frozen_slice.records
        ),
        diagnostic_candidate_ids=tuple(item.candidate_id for item in result.candidates),
        diagnostic_cluster_ids=tuple(item.cluster_id for item in result.clusters),
        patterns=tuple(patterns),
        assessments=assessments,
        workflows=workflows,
        versions=tuple(sorted(result.scan_run.versions.items())),
        hashes=tuple(sorted(result.scan_run.hashes.items())),
        statuses=(
            ("provider_call_performed", "false"),
            ("human_review_status", summary["human_review_status"]),
            ("approved_workflow_status", summary["approved_workflow_status"]),
            ("skill_candidate_status", summary["skill_candidate_status"]),
            ("result_hash", result.result_hash),
        ),
        empty_states=(
            ("patterns", "No recurring pattern was detected."),
            ("assessment", "No eligible pattern assessment is available."),
            ("workflow", "No WorkflowCandidate proposal is available."),
            ("safe_demo", "Safe demo mode is required; no fixture was read."),
        ),
    )
