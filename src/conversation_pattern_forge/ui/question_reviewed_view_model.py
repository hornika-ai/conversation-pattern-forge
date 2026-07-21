"""Pure immutable display projection for the question-reviewed product demo."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from conversation_pattern_forge.public_reviewed_core_slice import PreparedReviewRun
from conversation_pattern_forge.question_reviewed_product_demo import (
    CompletedQuestionReviewedDemo,
)


class QuestionReviewedViewModelError(ValueError):
    """Console-safe failure while projecting the public product demo."""


def _fail(code: str) -> QuestionReviewedViewModelError:
    return QuestionReviewedViewModelError(f"question_reviewed_view_model:{code}")


@dataclass(frozen=True, slots=True)
class DisplaySourceContext:
    status: str
    compact_label: str
    parser_contract_label: str
    source_class: str
    conversation_count: int | None
    read_only: bool
    upstream_preparation_summary: str
    synthetic_warning: str
    calculated_results_note: str


@dataclass(frozen=True, slots=True)
class DisplayAnalysisSummary:
    status_label: str
    completed_count: int
    total_count: int
    current_boundary: str | None


@dataclass(frozen=True, slots=True)
class DisplayReviewedCandidate:
    title: str
    match_label: str
    summary: str
    key_signals: tuple[str, ...]
    candidate_id: str
    rank: int
    score: float
    reasons: tuple[str, ...]
    evidence_ref_count: int
    review_state: str
    classification: str | None
    parser_note_path: str
    evidence_refs: tuple[str, ...]
    review_history: tuple[str, ...]
    latest_human_rationale: str | None


@dataclass(frozen=True, slots=True)
class DisplayReviewedPattern:
    title: str
    summary: str
    confidence_label: str
    shared_gestures: tuple[str, ...]
    pattern_id: str
    occurrence_ids: tuple[str, ...]
    distinct_conversation_count: int


@dataclass(frozen=True, slots=True)
class DisplayReviewedAssessment:
    route_label: str
    status_label: str
    summary: str
    assessment_id: str
    pattern_id: str
    route: str
    rationale: str
    uncertainties: tuple[str, ...]
    status: str


@dataclass(frozen=True, slots=True)
class DisplayReviewedWorkflowStep:
    step_id: str
    action: str
    raw_action: str
    description: str
    inputs: tuple[str, ...]
    raw_inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    raw_outputs: tuple[str, ...]
    evidence_occurrence_ids: tuple[str, ...]
    execution_mode: str
    raw_execution_mode: str
    source: str
    raw_source: str


@dataclass(frozen=True, slots=True)
class DisplayReviewedEvidence:
    conversation_title: str
    summary: str
    primary_signal: str
    occurrence_id: str
    candidate_id: str
    pseudonymous_conversation_id: str
    evidence_refs: tuple[str, ...]
    message_refs: tuple[str, ...]
    parser_note_path: str


@dataclass(frozen=True, slots=True)
class DisplayReviewedWorkflow:
    title: str
    goal: str
    plain_language_summary: str
    suggested_sequence: tuple[str, ...]
    inputs: tuple[str, ...]
    raw_inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    raw_outputs: tuple[str, ...]
    workflow_id: str
    pattern_id: str
    assessment_id: str
    status: str
    status_label: str
    approval_label: str
    constraints: tuple[str, ...]
    raw_constraints: tuple[str, ...]
    steps: tuple[DisplayReviewedWorkflowStep, ...]
    evidence: tuple[DisplayReviewedEvidence, ...]


@dataclass(frozen=True, slots=True)
class DisplayComparisonSet:
    reviewed_count: int
    total_candidate_count: int
    selected_count: int
    selected_titles: tuple[str, ...]
    can_confirm: bool
    confirm_label: str | None
    explanation: str


@dataclass(frozen=True, slots=True)
class DisplayAnalysisLineageBoundary:
    label: str
    status: str
    detail: str


@dataclass(frozen=True, slots=True)
class QuestionReviewedViewModel:
    source_context: DisplaySourceContext
    analysis_summary: DisplayAnalysisSummary
    question: str
    status: str
    banners: tuple[str, ...]
    counters: tuple[tuple[str, int], ...]
    summary_metrics: tuple[tuple[str, int], ...]
    reviewed_candidate_count: int
    selected_candidate_count: int
    possible_match_count: int
    review_status_label: str
    comparison_set: DisplayComparisonSet
    analysis_lineage: tuple[DisplayAnalysisLineageBoundary, ...]
    candidates: tuple[DisplayReviewedCandidate, ...]
    patterns: tuple[DisplayReviewedPattern, ...]
    assessments: tuple[DisplayReviewedAssessment, ...]
    workflows: tuple[DisplayReviewedWorkflow, ...]
    hashes: tuple[tuple[str, str], ...]
    versions: tuple[tuple[str, str], ...]
    statuses: tuple[tuple[str, str], ...]
    empty_states: tuple[tuple[str, str], ...]


_SIGNAL_LABELS = {
    "compare_options": "Compare options",
    "draft_instruction": "Draft instructions",
    "frame_intent": "Frame intent",
    "package_or_deliver": "Package or deliver",
    "select": "Select a direction",
    "question_relevance": "Matches the selected question",
    "user_expected_result": "Defines an expected result",
    "user_goal_constraint_correction_refusal_decision": "Contains an explicit decision",
    "observed_file_artifact_tool_or_model": "Uses an observable tool or artifact",
}

_WORKFLOW_DISPLAY_LABELS = {
    "instruction_context": "Instruction context",
    "draft_instruction_artifact": "Draft instruction artifact",
    "draft_instruction": "Draft instruction",
    "proposal_only_until_version_targeted_human_review": (
        "Human review required before approval"
    ),
    "synthetic_fixture_evidence_only": "Synthetic evidence only",
    "safe_demo_mode_required": "Safe demo mode required",
    "no_external_writes": "No external writes",
    "no_provider_calls": "No provider calls",
    "human_must_verify_source_context_and_constraints": (
        "Human verification of context and constraints required"
    ),
    "proposal_only": "Proposal only",
    "configured_gesture_template": "Configured gesture template",
    "proposed": "Proposed",
}

_ANALYSIS_BOUNDARY_LABELS = (
    "Validated Parser V1.4 pack",
    "Discovery request",
    "Scan specification",
    "Canonical ranking",
    "Conversation candidates",
    "Append-only review ledger",
    "Local evidence approval",
    "Verified reviewed-Core run",
    "Frozen evidence slice",
    "Episodes",
    "Comparable occurrences",
    "Recurring pattern",
    "Pattern assessment",
    "Conditional workflow proposal",
    "Read-only product projection",
)


def _workflow_label(value: str) -> str:
    try:
        return _WORKFLOW_DISPLAY_LABELS[value]
    except KeyError as error:
        raise _fail("unknown_workflow_display_token") from error


def initial_source_context() -> DisplaySourceContext:
    """Describe the declared source without touching the profile or snapshot."""
    return DisplaySourceContext(
        status="not_materialized",
        compact_label="Source · Public synthetic Parser V1.4 demo pack · Prepared after you start",
        parser_contract_label="Parser V1.4",
        source_class="public-fixture",
        conversation_count=None,
        read_only=False,
        upstream_preparation_summary=(
            "A separate Parser prepares a validated conversation pack before "
            "Conversation Pattern Forge analyzes it."
        ),
        synthetic_warning="This public demo uses synthetic conversations.",
        calculated_results_note=(
            "Ranking, review state, patterns, assessment, and workflow proposal are "
            "calculated by the real public pipeline after you start."
        ),
    )


def _source_context(prepared: PreparedReviewRun) -> DisplaySourceContext:
    count = prepared.scan_run.counts.get("conversations")
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise _fail("invalid_source_conversation_count")
    return DisplaySourceContext(
        status="validated",
        compact_label=(
            "Source corpus · Validated Parser V1.4 pack · Public synthetic demo · "
            f"{count} conversations · Read-only"
        ),
        parser_contract_label="Parser V1.4",
        source_class="public-fixture",
        conversation_count=count,
        read_only=True,
        upstream_preparation_summary=(
            "A separate Parser prepared this validated pack; Conversation Pattern Forge "
            "reads it without reparsing an export or modifying the source."
        ),
        synthetic_warning="The analyzed conversations are synthetic public fixtures.",
        calculated_results_note=(
            "The ranking and every downstream result shown here were calculated for this run."
        ),
    )


def _conversation_title(relative_note_path: str) -> str:
    stem = PurePosixPath(relative_note_path).stem
    if " - " in stem:
        stem = stem.split(" - ", 1)[1]
    return stem or "Synthetic conversation"


def _reason_key(reason: str) -> str:
    key = reason.split("|", 1)[0]
    if key.startswith("explicit_work_gesture:"):
        return key.split(":", 1)[1]
    return key


def _key_signals(reasons: tuple[str, ...]) -> tuple[str, ...]:
    values = []
    for reason in reasons:
        key = _reason_key(reason)
        label = _SIGNAL_LABELS.get(key)
        if label and label not in values:
            values.append(label)
    return tuple(values[:5])


def _candidate_summary(signals: tuple[str, ...]) -> str:
    values = set(signals)
    if {"Frame intent", "Draft instructions", "Package or deliver"}.issubset(values):
        return (
            "This conversation frames an intent, drafts structured instructions, "
            "and prepares a concrete deliverable."
        )
    if {"Compare options", "Draft instructions", "Select a direction"}.issubset(values):
        return (
            "This conversation drafts a prompt, compares alternatives, and selects "
            "a direction for the resulting work."
        )
    if signals:
        return "This conversation contains reusable work signals: " + ", ".join(
            item.lower() for item in signals[:3]
        ) + "."
    return "This conversation contains evidence relevant to the selected question."


def _review_status(state: str, classification: str | None) -> str:
    if state == "selected":
        return "Selected for analysis"
    if state == "rejected":
        return "Rejected"
    if state == "classified":
        return "Reviewed — decision needed"
    if state == "inspected":
        return "Inspection in progress"
    if classification:
        return "Reviewed"
    return "Not reviewed"


def _workflow_summary(steps: tuple[DisplayReviewedWorkflowStep, ...]) -> str:
    if not steps:
        return "No configured workflow steps are available."
    if len(steps) == 1:
        return (
            "Turn the reviewed context into a draft instruction artifact, then have a "
            "person verify the source context and constraints."
        )
    return (
        f"Follow {len(steps)} configured steps to turn the reviewed inputs into the "
        "proposed outputs, with human verification before use."
    )


def _comparison_projection(
    candidates: tuple[DisplayReviewedCandidate, ...],
) -> DisplayComparisonSet:
    reviewed_count = sum(item.classification is not None for item in candidates)
    selected = tuple(item for item in candidates if item.review_state == "selected")
    selected_count = len(selected)
    if selected_count == 0:
        label = None
        explanation = (
            "Include at least one relevant conversation before confirming the comparison set."
        )
    elif selected_count == 1:
        label = "Confirm this one-conversation set"
        explanation = (
            "This valid one-conversation set can be analyzed, but it cannot establish "
            "recurrence or produce a workflow proposal."
        )
    else:
        label = "Confirm comparison set"
        explanation = (
            "These conversations will be compared for a stable recurring way of working."
        )
    return DisplayComparisonSet(
        reviewed_count=reviewed_count,
        total_candidate_count=len(candidates),
        selected_count=selected_count,
        selected_titles=tuple(item.title for item in selected),
        can_confirm=selected_count > 0,
        confirm_label=label,
        explanation=explanation,
    )


def initial_analysis_lineage() -> tuple[DisplayAnalysisLineageBoundary, ...]:
    """Describe the real execution boundaries before a demo run starts."""
    return tuple(
        DisplayAnalysisLineageBoundary(
            label=label,
            status="Waiting",
            detail="No boundary is active before the public demo starts.",
        )
        for label in _ANALYSIS_BOUNDARY_LABELS
    )


def initial_analysis_summary() -> DisplayAnalysisSummary:
    return DisplayAnalysisSummary(
        status_label="Waiting to start",
        completed_count=0,
        total_count=len(_ANALYSIS_BOUNDARY_LABELS),
        current_boundary=None,
    )


def _analysis_summary(
    lineage: tuple[DisplayAnalysisLineageBoundary, ...],
) -> DisplayAnalysisSummary:
    completed = sum(item.status == "Complete" for item in lineage)
    current = next(
        (
            item.label
            for item in lineage
            if item.status in {"In progress", "Current"}
        ),
        None,
    )
    return DisplayAnalysisSummary(
        status_label=(
            f"{completed}/{len(lineage)} boundaries complete"
            + (f" · {current}" if current else "")
        ),
        completed_count=completed,
        total_count=len(lineage),
        current_boundary=current,
    )


def _analysis_lineage(
    prepared: PreparedReviewRun,
    completed: CompletedQuestionReviewedDemo | None,
    *,
    pattern_count: int,
    assessment_count: int,
    workflow_count: int,
) -> tuple[DisplayAnalysisLineageBoundary, ...]:
    event_count = len(prepared.ledger.events)
    reviewed_core_complete = completed is not None

    def boundary(label: str, status: str, detail: str) -> DisplayAnalysisLineageBoundary:
        return DisplayAnalysisLineageBoundary(label=label, status=status, detail=detail)

    values = [
        boundary("Validated Parser V1.4 pack", "Complete", "The materialized public pack passed the existing reader contract."),
        boundary("Discovery request", "Complete", "The selected approved demo question is bound to this run."),
        boundary("Scan specification", "Complete", "Deterministic query constraints and versions are recorded."),
        boundary("Canonical ranking", "Complete", "Ranking was calculated once and is reused by every later projection."),
        boundary("Conversation candidates", "Complete", f"{len(prepared.candidates)} possible matches retain their evidence references."),
        boundary(
            "Append-only review ledger",
            "Complete" if reviewed_core_complete else "In progress",
            f"{event_count} explicit human review event{'s' if event_count != 1 else ''} recorded.",
        ),
        boundary(
            "Local evidence approval",
            "Complete" if reviewed_core_complete else "Pending",
            "approved_for_local_analysis is explicit and separate from candidate selection."
            if reviewed_core_complete
            else (
                "approved_for_local_analysis has not been recorded; it requires a confirmed "
                "comparison set and explicit local evidence approval."
            ),
        ),
        boundary(
            "Verified reviewed-Core run",
            "Complete" if reviewed_core_complete else "Pending",
            "The completed run is immutable and lineage-verified."
            if reviewed_core_complete
            else "Not created before approval.",
        ),
        boundary(
            "Frozen evidence slice",
            "Complete" if reviewed_core_complete else "Pending",
            f"{len(completed.completed_run.frozen_slices) if completed else 0} selected-evidence slice created."
            if reviewed_core_complete
            else "Not created before approval.",
        ),
        boundary(
            "Episodes",
            "Complete" if reviewed_core_complete else "Pending",
            f"{len(completed.completed_run.episodes) if completed else 0} episode{'s' if not completed or len(completed.completed_run.episodes) != 1 else ''} derived from the frozen slice."
            if reviewed_core_complete
            else "Not derived before reviewed-Core completion.",
        ),
        boundary(
            "Comparable occurrences",
            "Complete" if reviewed_core_complete else "Pending",
            f"{len(completed.completed_run.occurrences) if completed else 0} occurrence{'s' if not completed or len(completed.completed_run.occurrences) != 1 else ''} normalized from the episodes."
            if reviewed_core_complete
            else "Not derived before reviewed-Core completion.",
        ),
    ]
    for label, count, created_detail, absent_detail in (
        ("Recurring pattern", pattern_count, "Stable recurrence detected across reviewed conversations.", "No stable cross-conversation recurrence was detected."),
        ("Pattern assessment", assessment_count, "The detected pattern has a separate routed assessment.", "No assessment exists without a recurring pattern."),
        ("Conditional workflow proposal", workflow_count, "A conditional proposal-only workflow candidate was derived.", "No workflow proposal exists without an eligible assessment."),
    ):
        values.append(
            boundary(
                label,
                "Complete" if count else "Not created" if reviewed_core_complete else "Pending",
                created_detail if count else absent_detail if reviewed_core_complete else "Waits for reviewed-Core completion.",
            )
        )
    values.append(
        boundary(
            "Read-only product projection",
            "Current",
            "This interface presents the verified state; it does not approve or execute a workflow.",
        )
    )
    return tuple(values)


def _candidate_projection(state: PreparedReviewRun) -> tuple[DisplayReviewedCandidate, ...]:
    effective = {item.candidate_id: item for item in state.ledger.effective_states()}
    links = {item.candidate_id: item.relative_note_path for item in state.note_links}
    history = {
        candidate_id: tuple(
            (
                f"{event.sequence}. {event.action.value}"
                + (
                    f" — {event.classification.value}"
                    if event.classification is not None
                    else ""
                )
            )
            for event in state.ledger.events
            if event.candidate_id == candidate_id
        )
        for candidate_id in state.session.ordered_candidate_ids
    }
    return tuple(
        DisplayReviewedCandidate(
            title=_conversation_title(links[candidate.candidate_id]),
            match_label="Possible match",
            summary=_candidate_summary(_key_signals(candidate.reasons)),
            key_signals=_key_signals(candidate.reasons),
            candidate_id=candidate.candidate_id,
            rank=rank,
            score=candidate.score,
            reasons=candidate.reasons,
            evidence_ref_count=len(candidate.evidence_refs),
            review_state=effective[candidate.candidate_id].state.value,
            classification=(
                effective[candidate.candidate_id].classification.value
                if effective[candidate.candidate_id].classification
                else None
            ),
            parser_note_path=links[candidate.candidate_id],
            evidence_refs=candidate.evidence_refs,
            review_history=history[candidate.candidate_id],
            latest_human_rationale=effective[candidate.candidate_id].latest_human_rationale,
        )
        for rank, candidate in enumerate(state.candidates, start=1)
    )


def build_question_reviewed_view_model(
    prepared: PreparedReviewRun,
    completed: CompletedQuestionReviewedDemo | None = None,
) -> QuestionReviewedViewModel:
    """Project reviewed state without filesystem access or new derivation."""
    candidates = _candidate_projection(prepared)
    patterns: tuple[DisplayReviewedPattern, ...] = ()
    assessments: tuple[DisplayReviewedAssessment, ...] = ()
    workflows: tuple[DisplayReviewedWorkflow, ...] = ()
    episode_count = occurrence_count = 0
    result_hash = "not_created"
    if completed is not None:
        result = completed.pattern_workflow
        episode_count = len(completed.completed_run.episodes)
        occurrence_count = len(completed.completed_run.occurrences)
        assessments = tuple(
            DisplayReviewedAssessment(
                route_label=(
                    "Reusable workflow"
                    if item.primary_route == "workflow"
                    else item.primary_route.replace("_", " ").title()
                ),
                status_label=item.status.title(),
                summary=(
                    f"The pattern appears in {item.structured_response['supporting_distinct_conversation_count']} "
                    "distinct reviewed conversations and shares the work gesture"
                    + (
                        "s "
                        if len(item.structured_response["shared_guided_gestures"]) != 1
                        else " "
                    )
                    + ", ".join(
                        _SIGNAL_LABELS.get(value, value.replace("_", " ").title())
                        for value in item.structured_response["shared_guided_gestures"]
                    )
                    + "."
                ),
                assessment_id=item.assessment_id,
                pattern_id=item.pattern_id,
                route=item.primary_route,
                rationale=item.rationale,
                uncertainties=item.uncertainties,
                status=item.status,
            )
            for item in result.assessments
        )
        assessments_by_pattern = {
            item.pattern_id: item for item in result.assessments
        }
        patterns = tuple(
            DisplayReviewedPattern(
                title=(
                    "Reusable instruction-drafting workflow"
                    if "draft_instruction"
                    in assessments_by_pattern[item.pattern_id].structured_response[
                        "shared_guided_gestures"
                    ]
                    else "Recurring way of working"
                ),
                summary=(
                    f"CPF found the same structured work gesture across "
                    f"{item.distinct_conversation_count} reviewed conversations."
                ),
                confidence_label="Deterministic recurrence threshold met",
                shared_gestures=tuple(
                    _SIGNAL_LABELS.get(value, value.replace("_", " ").title())
                    for value in assessments_by_pattern[item.pattern_id].structured_response[
                        "shared_guided_gestures"
                    ]
                ),
                pattern_id=item.pattern_id,
                occurrence_ids=item.occurrence_ids,
                distinct_conversation_count=item.distinct_conversation_count,
            )
            for item in result.detection.patterns
        )
        proposals = {item.workflow_candidate.workflow_id: item for item in result.proposals}
        candidates_by_id = {item.candidate_id: item for item in candidates}
        def project_step(step) -> DisplayReviewedWorkflowStep:
            return DisplayReviewedWorkflowStep(
                step_id=step.step_id,
                action=_workflow_label(step.action),
                raw_action=step.action,
                description=step.description,
                inputs=tuple(_workflow_label(value) for value in step.input_refs),
                raw_inputs=step.input_refs,
                outputs=tuple(_workflow_label(value) for value in step.output_refs),
                raw_outputs=step.output_refs,
                evidence_occurrence_ids=step.evidence_occurrence_ids,
                execution_mode=_workflow_label(step.execution_mode),
                raw_execution_mode=step.execution_mode,
                source=_workflow_label(step.step_source),
                raw_source=step.step_source,
            )

        workflows = tuple(
            DisplayReviewedWorkflow(
                title="Reusable instruction-drafting workflow",
                goal=item.steps[0].description,
                plain_language_summary=_workflow_summary(
                    tuple(project_step(step) for step in item.steps)
                ),
                suggested_sequence=tuple(step.description for step in item.steps),
                inputs=tuple(
                    dict.fromkeys(
                        _workflow_label(value)
                        for step in item.steps
                        for value in step.input_refs
                    )
                ),
                raw_inputs=tuple(
                    dict.fromkeys(value for step in item.steps for value in step.input_refs)
                ),
                outputs=tuple(
                    dict.fromkeys(
                        _workflow_label(value)
                        for step in item.steps
                        for value in step.output_refs
                    )
                ),
                raw_outputs=tuple(
                    dict.fromkeys(value for step in item.steps for value in step.output_refs)
                ),
                workflow_id=item.workflow_id,
                pattern_id=item.source_pattern_id,
                assessment_id=item.assessment_id,
                status=item.status,
                status_label=_workflow_label(item.status),
                approval_label="not approved",
                constraints=tuple(_workflow_label(value) for value in item.constraints),
                raw_constraints=item.constraints,
                steps=tuple(project_step(step) for step in item.steps),
                evidence=tuple(
                    DisplayReviewedEvidence(
                        conversation_title=candidates_by_id[link.candidate_id].title,
                        summary=(
                            f"Comparable evidence from {candidates_by_id[link.candidate_id].title} "
                            "supports this recurring workflow."
                        ),
                        primary_signal=(
                            candidates_by_id[link.candidate_id].key_signals[0]
                            if candidates_by_id[link.candidate_id].key_signals
                            else "Reviewed evidence"
                        ),
                        occurrence_id=link.occurrence_id,
                        candidate_id=link.candidate_id,
                        pseudonymous_conversation_id=link.pseudonymous_conversation_id,
                        evidence_refs=link.evidence_refs,
                        message_refs=link.message_refs,
                        parser_note_path=link.parser_note_path,
                    )
                    for link in proposals[item.workflow_id].evidence_links
                ),
            )
            for item in result.workflows
        )
        result_hash = result.result_hash
    comparison_set = _comparison_projection(candidates)
    reviewed_count = comparison_set.reviewed_count
    selected_count = comparison_set.selected_count
    possible_match_count = len(candidates)
    if completed is not None:
        summary_metrics: tuple[tuple[str, int], ...] = (
            ("Evidence episodes", episode_count),
            ("Comparable evidence", occurrence_count),
            ("Recurring patterns", len(patterns)),
            ("Proposed workflows", len(workflows)),
        )
        review_status_label = "Local analysis complete"
    else:
        review_status_label = (
            "Ready for local analysis"
            if selected_count
            else "Review in progress"
            if prepared.ledger.events
            else "Not started"
        )
        summary_metrics = (
            ("Candidate conversations", len(candidates)),
            ("Possible matches", possible_match_count),
            ("Selected", selected_count),
        )
    lineage = _analysis_lineage(
        prepared,
        completed,
        pattern_count=len(patterns),
        assessment_count=len(assessments),
        workflow_count=len(workflows),
    )
    return QuestionReviewedViewModel(
        source_context=_source_context(prepared),
        analysis_summary=_analysis_summary(lineage),
        question=prepared.request.human_request,
        status="core_complete" if completed is not None else prepared.manifest["status"],
        banners=("public fixture", "question-driven", "explicit review", "no provider"),
        counters=(
            ("Ranked candidates", len(candidates)),
            ("Review events", len(prepared.ledger.events)),
            ("Episodes", episode_count),
            ("ComparableOccurrences", occurrence_count),
            ("RecurringPatterns", len(patterns)),
            ("PatternAssessments", len(assessments)),
            ("WorkflowCandidates", len(workflows)),
        ),
        summary_metrics=summary_metrics,
        reviewed_candidate_count=reviewed_count,
        selected_candidate_count=selected_count,
        possible_match_count=possible_match_count,
        review_status_label=review_status_label,
        comparison_set=comparison_set,
        analysis_lineage=lineage,
        candidates=candidates,
        patterns=patterns,
        assessments=assessments,
        workflows=workflows,
        hashes=(
            ("scan_spec_hash", prepared.scan_spec.spec_hash),
            ("scan_result_hash", prepared.scan_run.result_hash),
            ("review_ledger_hash", prepared.ledger.ledger_hash),
            ("reviewed_core_run_hash", prepared.manifest["run_hash"]),
            ("pattern_workflow_result_hash", result_hash),
        ),
        versions=tuple(sorted(prepared.scan_run.versions.items())),
        statuses=(
            ("provider_call_performed", "false"),
            ("human_review_status", "recorded" if prepared.ledger.events else "not_started"),
            ("evidence_review_status", "approved_for_local_analysis" if completed else "pending"),
            ("workflow_review_status", "not_started"),
            ("approved_workflow_status", "not_created"),
            ("skill_candidate_status", "not_created"),
        ),
        empty_states=(
            ("reviewed_core", "Complete explicit review and local approval to create reviewed-Core."),
            ("patterns", "No recurring pattern was detected for the selected evidence."),
            ("assessment", "No PatternAssessment is available."),
            ("workflow", "No WorkflowCandidate proposal is available."),
        ),
    )
