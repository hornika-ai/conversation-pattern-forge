"""Read-only public synthetic demonstrations for Conversation Pattern Forge."""

from __future__ import annotations

import tempfile
from pathlib import Path

import streamlit as st

from conversation_pattern_forge.adapters.parser_pack_v5 import (
    ADAPTER_VERSION,
    adapt_public_parser_shaped_pack,
)
from conversation_pattern_forge.corpus_discovery_pipeline import run_corpus_discovery
from conversation_pattern_forge.privacy.sharing_policy import safe_demo_mode_enabled
from conversation_pattern_forge.public_reviewed_core_slice import (
    PublicReviewedCoreSliceError,
)
from conversation_pattern_forge.question_reviewed_product_demo import (
    CompletedQuestionReviewedDemo,
    DEFAULT_PUBLIC_SYNTHETIC_DEMO_QUESTION,
    PUBLIC_SYNTHETIC_DEMO_QUESTIONS,
    PreparedQuestionReviewedDemo,
    QuestionReviewedProductDemoError,
    continue_question_reviewed_demo,
    prepare_question_reviewed_demo,
    record_question_review_event,
    validate_materialized_parser_note_reference,
)
from conversation_pattern_forge.ui.demo_view_model import DemoViewModel, build_demo_view_model
from conversation_pattern_forge.ui.question_reviewed_view_model import (
    DisplayAnalysisSummary,
    DisplayAnalysisLineageBoundary,
    DisplaySourceContext,
    QuestionReviewedViewModel,
    build_question_reviewed_view_model,
    initial_analysis_lineage,
    initial_analysis_summary,
    initial_source_context,
)


SAFE_DEMO_MODE_DEFAULT = True
COMPONENT_STATUS = "implemented_public_synthetic_read_only"
CORPUS_RUN_BUTTON = "Run synthetic corpus discovery"
QUESTION_RUN_BUTTON = "Find candidate conversations"
QUESTION_MODE = "Question-reviewed workflow"
CORPUS_MODE = "Advanced diagnostics"
QUESTION_STEPS = ("Question", "Candidates", "Review", "Pattern", "Workflow")
QUESTION_STAGE_VALUES = tuple(item.lower() for item in QUESTION_STEPS)
COMPLETED_RUN_ERROR = "public_reviewed_core_slice:completed_core_run_is_immutable"
COMPLETED_RUN_READ_ONLY_MESSAGE = (
    "This demo run is complete and read-only.\n\n"
    "Start a new demo to review different evidence."
)


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _run_public_fixture() -> tuple[object, DemoViewModel]:
    if not safe_demo_mode_enabled():
        raise RuntimeError("Safe demo mode is required; no fixture was read.")
    root = _repository_root()
    fixture = root / "fixtures/synthetic/parser_pattern_discovery_pack"
    pack = adapt_public_parser_shaped_pack(fixture)
    result = run_corpus_discovery(
        pack,
        repository_root=root,
        adapter_version=ADAPTER_VERSION,
        approved_at="2026-07-19T00:00:00Z",
        segmentation_version="1.0.0",
    )
    return result, build_demo_view_model(result)


def _render_pairs(values: tuple[tuple[str, str], ...]) -> None:
    for label, value in values:
        st.text(f"{label}: {value}")


def _apply_product_style() -> None:
    st.markdown(
        """
        <style>
        :root {
          --cpf-charcoal: #21211E;
          --cpf-pearl: #F7F7F2;
          --cpf-iris: #A6D8D9;
          --cpf-gold: #DBAC53;
        }
        .stApp { background: var(--cpf-charcoal); color: var(--cpf-pearl); }
        h1, h2, h3 { font-family: "Space Grotesk", "Inter", system-ui, sans-serif; }
        [data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"] {
          font-family: "Inter", system-ui, sans-serif;
        }
        [data-testid="stCode"] code { font-family: "Space Mono", ui-monospace, monospace; }
        .cpf-eyebrow { color: var(--cpf-iris); font-size: .82rem; letter-spacing: .08em;
          text-transform: uppercase; font-weight: 700; }
        .cpf-product-card { border: 1px solid #4b4b45; border-radius: .8rem;
          padding: 1rem 1.15rem; margin-bottom: .8rem; background: #282824; }
        .cpf-badge { display: inline-block; border: 1px solid var(--cpf-iris);
          border-radius: 99px; padding: .15rem .55rem; color: var(--cpf-iris);
          font-size: .78rem; font-weight: 700; }
        .cpf-gold { color: var(--cpf-gold); }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_parser_note_reference(
    parser_pack_root: Path,
    relative_note_path: str,
    *,
    label: str,
) -> None:
    """Render a validated copyable reference without claiming URL navigation."""
    try:
        reference = validate_materialized_parser_note_reference(
            parser_pack_root,
            relative_note_path,
        )
    except QuestionReviewedProductDemoError as error:
        st.error(str(error))
        return
    st.caption(label)
    st.code(reference.relative_note_path, language=None, wrap_lines=True)


def _render_corpus_result(view: DemoViewModel) -> None:
    st.success(" · ".join(view.banners))
    columns = st.columns(len(view.counters))
    for column, (label, value) in zip(columns, view.counters, strict=True):
        column.metric(label, value)

    corpus_tab, patterns_tab, assessment_tab, workflow_tab, determinism_tab = st.tabs(
        ["Corpus", "Patterns & evidence", "Assessment", "Workflow proposal", "Determinism"]
    )
    with corpus_tab:
        st.subheader("Corpus-wide approval")
        st.text(f"approval_id: {view.approval_id}")
        st.text(f"scope: {view.approval_scope}")
        st.write("Retained conversations", list(view.retained_conversation_ids))
        st.info("Atlas candidates and clusters are diagnostic and non-filtering.")
        st.write("Diagnostic candidates", list(view.diagnostic_candidate_ids))
        st.write("Diagnostic clusters", list(view.diagnostic_cluster_ids))

    with patterns_tab:
        if not view.patterns:
            st.info(dict(view.empty_states)["patterns"])
        else:
            selected_id = st.selectbox(
                "Recurring pattern", tuple(item.pattern_id for item in view.patterns)
            )
            pattern = next(item for item in view.patterns if item.pattern_id == selected_id)
            st.text(f"distinct conversations: {pattern.distinct_conversation_count}")
            for evidence in pattern.evidence:
                st.subheader(evidence.occurrence_id)
                st.text(f"synthetic conversation: {evidence.conversation_id}")
                st.write("message refs", list(evidence.message_refs))
                for excerpt in evidence.excerpts:
                    st.code(excerpt)

    with assessment_tab:
        if not view.assessments:
            st.info(dict(view.empty_states)["assessment"])
        else:
            for assessment in view.assessments:
                st.subheader(assessment.assessment_id)
                st.text(f"route: {assessment.route}")
                st.text(f"status: {assessment.status} — {assessment.approval_label}")
                st.write(assessment.rationale)
                st.write("Uncertainties", list(assessment.uncertainties))

    with workflow_tab:
        if not view.workflows:
            st.info(dict(view.empty_states)["workflow"])
        else:
            for workflow in view.workflows:
                st.subheader(workflow.workflow_id)
                st.text(f"status: {workflow.status} — {workflow.approval_label}")
                st.write("Constraints", list(workflow.constraints))
                for step in workflow.steps:
                    st.markdown(f"**{step.step_id}: {step.action}**")
                    st.text(f"{step.execution_mode} · {step.source}")
                    st.write(step.description)
                    st.write("Inputs", list(step.inputs))
                    st.write("Outputs", list(step.outputs))
                    st.write("evidence_occurrence_ids", list(step.evidence_occurrence_ids))

    with determinism_tab:
        st.subheader("Versions")
        _render_pairs(view.versions)
        st.subheader("Hashes")
        _render_pairs(view.hashes)
        st.subheader("Run status")
        _render_pairs(view.statuses)


def _question_view() -> QuestionReviewedViewModel | None:
    prepared = st.session_state.cpf_question_prepared
    if prepared is None:
        return None
    completed = st.session_state.cpf_question_completed
    source = completed.prepared_demo.prepared if completed else prepared.prepared
    return build_question_reviewed_view_model(source, completed)


def _event_time(event_count: int) -> str:
    return f"2026-07-20T12:{event_count:02d}:00Z"


def _record_candidate_action(
    prepared: PreparedQuestionReviewedDemo,
    candidate_id: str,
    action: str,
    *,
    classification: str | None = None,
    rationale: str | None = None,
) -> bool:
    if st.session_state.get("cpf_question_completed") is not None:
        st.session_state.cpf_question_action_notice = COMPLETED_RUN_READ_ONLY_MESSAGE
        return False
    try:
        updated = record_question_review_event(
            prepared,
            candidate_id=candidate_id,
            action=action,
            classification=classification,
            human_rationale=rationale,
            recorded_at=_event_time(len(prepared.prepared.ledger.events)),
            repository_root=_repository_root(),
        )
    except PublicReviewedCoreSliceError as error:
        if str(error) != COMPLETED_RUN_ERROR:
            raise
        st.session_state.cpf_question_action_notice = COMPLETED_RUN_READ_ONLY_MESSAGE
        return False
    st.session_state.cpf_question_prepared = updated
    return True


def _set_question_stage(stage: str) -> None:
    st.session_state.cpf_question_stage = stage
    st.session_state.cpf_question_step_sync_required = True


def _canonical_question_stage(value: object, *, fallback: object = "question") -> str:
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in QUESTION_STAGE_VALUES:
            return normalized
    if isinstance(fallback, str):
        normalized_fallback = fallback.strip().lower()
        if normalized_fallback in QUESTION_STAGE_VALUES:
            return normalized_fallback
    return "question"


def _sync_question_stage() -> None:
    st.session_state.cpf_question_stage = _canonical_question_stage(
        st.session_state.get("cpf_question_step_selector"),
        fallback=st.session_state.get("cpf_question_stage"),
    )


def _archive_current_question_run() -> None:
    if st.session_state.cpf_question_prepared is None:
        return
    archived = list(st.session_state.cpf_question_archived_runs)
    archived.append(
        (
            st.session_state.cpf_question_temp,
            st.session_state.cpf_question_prepared,
            st.session_state.cpf_question_completed,
        )
    )
    st.session_state.cpf_question_archived_runs = archived


def _start_question_run(question: str) -> None:
    if not safe_demo_mode_enabled():
        st.error("Safe demo mode is required; no fixture was read.")
        return
    temporary = tempfile.TemporaryDirectory(
        prefix="cpf-question-reviewed-demo-", dir="/private/tmp"
    )
    root = Path(temporary.name)
    try:
        prepared_value = prepare_question_reviewed_demo(
            workspace_directory=root / "parser-pack",
            review_directory=root / "reviewed-core",
            question=question,
            repository_root=_repository_root(),
            top_k=2,
        )
    except (QuestionReviewedProductDemoError, ValueError) as error:
        temporary.cleanup()
        st.error(str(error))
        return
    _archive_current_question_run()
    st.session_state.cpf_question_temp = temporary
    st.session_state.cpf_question_prepared = prepared_value
    st.session_state.cpf_question_completed = None
    st.session_state.cpf_question_candidate_id = None
    st.session_state.cpf_question_reset_confirmation = False
    st.session_state.cpf_question_change_requested = False
    st.session_state.cpf_question_scan_count += 1
    _set_question_stage("candidates")
    st.rerun()


def _question_step_states(view: QuestionReviewedViewModel | None) -> tuple[tuple[str, str], ...]:
    current = _canonical_question_stage(st.session_state.get("cpf_question_stage"))
    st.session_state.cpf_question_stage = current
    prepared = st.session_state.cpf_question_prepared
    completed = st.session_state.cpf_question_completed
    unlocked = {"question"}
    if prepared is not None:
        unlocked.update(("candidates", "review"))
    if completed is not None:
        unlocked.update(("pattern", "workflow"))
    complete = set()
    if prepared is not None:
        complete.add("question")
    if view is not None and (view.reviewed_candidate_count or completed is not None):
        complete.add("candidates")
    if completed is not None:
        complete.add("review")
    if view is not None and view.patterns and current == "workflow":
        complete.add("pattern")
    return tuple(
        (
            label,
            "current"
            if label.lower() == current
            else "locked"
            if label.lower() not in unlocked
            else "complete"
            if label.lower() in complete
            else "available",
        )
        for label in QUESTION_STEPS
    )


def _render_question_navigation(view: QuestionReviewedViewModel | None) -> None:
    states = _question_step_states(view)
    available = tuple(label for label, state in states if state != "locked")
    current = _canonical_question_stage(st.session_state.get("cpf_question_stage"))
    current_label = current.title()
    st.caption(f"Step {QUESTION_STAGE_VALUES.index(current) + 1} of 5 · {current_label}")
    if (
        st.session_state.cpf_question_step_sync_required
        or st.session_state.get("cpf_question_step_selector") not in available
    ):
        st.session_state.cpf_question_step_selector = current_label
        st.session_state.cpf_question_step_sync_required = False
    st.segmented_control(
        "Product journey",
        available,
        key="cpf_question_step_selector",
        on_change=_sync_question_stage,
        label_visibility="collapsed",
        width="content",
    )


def _render_analysis_lineage(view: QuestionReviewedViewModel | None) -> None:
    lineage: tuple[DisplayAnalysisLineageBoundary, ...] = (
        view.analysis_lineage if view is not None else initial_analysis_lineage()
    )
    summary: DisplayAnalysisSummary = (
        view.analysis_summary if view is not None else initial_analysis_summary()
    )
    st.markdown(f"**Analysis status · {summary.status_label}**")
    st.caption(
        "The five product steps guide your review. The analysis status below tracks the "
        "separate evidence and computation boundaries."
    )
    with st.expander("How this analysis was produced", expanded=False):
        for item in lineage:
            st.markdown(f"**{item.label}** · {item.status}  ")
            st.caption(item.detail)


def _render_source_context(source: DisplaySourceContext) -> None:
    st.caption(source.compact_label)


def _render_product_dashboard(view: QuestionReviewedViewModel) -> None:
    columns = st.columns(len(view.summary_metrics))
    for column, (label, value) in zip(columns, view.summary_metrics, strict=True):
        column.metric(label, value)


def _centered_content(width: int):
    with st.container(horizontal_alignment="center"):
        return st.container(width=width)


def _open_candidate(
    candidate_id: str,
) -> None:
    st.session_state.cpf_question_candidate_id = candidate_id
    _set_question_stage("review")
    st.rerun()


def _render_candidate_traceability(
    prepared: PreparedQuestionReviewedDemo,
    candidate,
) -> None:
    st.text(f"candidate_id: {candidate.candidate_id}")
    st.write("Raw scoring reasons", list(candidate.reasons))
    st.write("Evidence references", list(candidate.evidence_refs))
    st.write("Review history", list(candidate.review_history) or ["No recorded event"])
    if candidate.latest_human_rationale:
        st.write("Latest human rationale", candidate.latest_human_rationale)
    _render_parser_note_reference(
        prepared.workspace.path,
        candidate.parser_note_path,
        label="Copy Parser note reference",
    )


def _render_candidate_cards(
    prepared: PreparedQuestionReviewedDemo,
    view: QuestionReviewedViewModel,
    *,
    read_only: bool,
) -> None:
    for candidate in view.candidates:
        with st.container(border=True):
            st.subheader(candidate.title, anchor=False)
            st.markdown('<span class="cpf-badge">Possible match</span>', unsafe_allow_html=True)
            st.markdown("**Why this may help**")
            st.write(candidate.summary)
            st.markdown("**What we found**")
            st.markdown("\n".join(f"- {item}" for item in candidate.key_signals))
            st.caption(
                "Review status: "
                + candidate.review_state.replace("_", " ").title()
            )
            label = "View evidence" if read_only else "Review conversation"
            if st.button(label, key=f"open-{candidate.candidate_id}", type="primary"):
                _open_candidate(candidate.candidate_id)
            with st.expander("Why this was retrieved", expanded=False):
                st.text(f"score: {candidate.score:.2f}")
                _render_candidate_traceability(prepared, candidate)


def _render_question_stage(source: DisplaySourceContext) -> None:
    prepared = st.session_state.cpf_question_prepared
    with _centered_content(880):
        st.header("What recurring way of working do you want to uncover?", anchor="question")
        st.write(
            "Conversation Pattern Forge analyzes a validated corpus of past AI conversations "
            "to uncover recurring ways of working. In real use, a separate Parser prepares "
            "this corpus from a ChatGPT/OpenAI conversation export. This public demo uses "
            "synthetic conversations under the same Parser V1.4 contract."
        )
        st.write(
            "The conversations are synthetic; the ranking, review state, recurring pattern, "
            "assessment, and workflow proposal are calculated by the real Conversation "
            "Pattern Forge pipeline during this run."
        )
        if prepared is not None:
            st.warning(
                "Changing the question starts a new synthetic demo run. "
                "The current reviewed run will not be rewritten."
            )
        question = st.selectbox(
            "Demo question",
            PUBLIC_SYNTHETIC_DEMO_QUESTIONS,
            index=PUBLIC_SYNTHETIC_DEMO_QUESTIONS.index(
                DEFAULT_PUBLIC_SYNTHETIC_DEMO_QUESTION
            ),
            key="cpf_question_selection",
        )
        st.caption("Next: review which conversations actually support this question")
        label = "Start new demo with this question" if prepared is not None else QUESTION_RUN_BUTTON
        if st.button(label, type="primary", key="start-question-run"):
            _start_question_run(question)
        if prepared is not None and st.button("Return to candidates", key="return-candidates"):
            _set_question_stage("candidates")
            st.rerun()
        with st.expander("How this conversation corpus was prepared", expanded=False):
            st.write(source.upstream_preparation_summary)
            st.write(
                "A separate, pre-existing Parser converts a ChatGPT/OpenAI conversation "
                "export into reconstructed conversations, messages, evidence references, "
                "and relative note paths. Conversation Pattern Forge reads that pack without "
                "reparsing the ZIP or modifying the source."
            )
            st.caption(
                "This bounded public demo contains two synthetic conversations. That is a "
                "demo constraint, not a general Conversation Pattern Forge corpus limit."
            )


def _render_candidates_stage(
    prepared: PreparedQuestionReviewedDemo,
    view: QuestionReviewedViewModel,
    *,
    read_only: bool,
) -> None:
    with _centered_content(920):
        st.markdown('<div class="cpf-eyebrow">Candidate conversations</div>', unsafe_allow_html=True)
        st.header("Conversations to review", anchor="candidates")
        st.write(f"{len(view.candidates)} possible matches found")
        st.write("Review each possibility before deciding what belongs in the comparison set.")
        if read_only:
            st.info(COMPLETED_RUN_READ_ONLY_MESSAGE)
        _render_product_dashboard(view)
        _render_candidate_cards(prepared, view, read_only=read_only)
        if st.button("Back to question", key="candidates-back-question"):
            _set_question_stage("question")
            st.rerun()


def _reject_candidate(prepared: PreparedQuestionReviewedDemo, candidate) -> None:
    _record_candidate_action(prepared, candidate.candidate_id, "reject")
    st.rerun()


def _next_discovered_candidate_id(
    view: QuestionReviewedViewModel,
    current_candidate_id: str,
) -> str | None:
    ordered = tuple(item.candidate_id for item in view.candidates)
    current_index = ordered.index(current_candidate_id)
    rotated = ordered[current_index + 1 :] + ordered[:current_index]
    states = {item.candidate_id: item.review_state for item in view.candidates}
    return next((candidate_id for candidate_id in rotated if states[candidate_id] == "discovered"), None)


def _show_next_discovered_candidate(
    view: QuestionReviewedViewModel,
    current_candidate_id: str,
) -> None:
    next_candidate_id = _next_discovered_candidate_id(view, current_candidate_id)
    if next_candidate_id is None:
        st.session_state.cpf_question_action_notice = (
            "Every candidate has been opened for review. Confirm the comparison set when ready."
        )
    else:
        st.session_state.cpf_question_candidate_id = next_candidate_id
    st.rerun()


def _confirm_comparison_set() -> None:
    try:
        completed_value = continue_question_reviewed_demo(
            st.session_state.cpf_question_prepared,
            approved_for_local_analysis=True,
            approved_at="2026-07-20T13:00:00Z",
            segmentation_version="1.0.0",
            repository_root=_repository_root(),
        )
    except (QuestionReviewedProductDemoError, ValueError) as error:
        st.error(str(error))
        return
    st.session_state.cpf_question_completed = completed_value
    _set_question_stage("pattern")
    st.rerun()


def _render_reset_controls(view: QuestionReviewedViewModel) -> None:
    with st.expander("Start over safely", expanded=False):
        st.write("A new demo session preserves the current append-only review run.")
        if st.button("Back to question", key="review-back-question"):
            st.session_state.cpf_question_change_requested = False
            _set_question_stage("question")
            st.rerun()
        if st.button("Change question", key="review-change-question"):
            st.session_state.cpf_question_change_requested = True
            _set_question_stage("question")
            st.rerun()
        if st.button("Reset current review", key="request-reset-review"):
            st.session_state.cpf_question_reset_confirmation = True
            st.rerun()
        if st.session_state.cpf_question_reset_confirmation:
            st.warning(
                "Confirming starts a new synthetic session with the same question. "
                "The existing ledger is retained unchanged."
            )
            if st.button("Confirm new review session", key="confirm-reset-review"):
                _start_question_run(view.question)
            if st.button("Cancel reset", key="cancel-reset-review"):
                st.session_state.cpf_question_reset_confirmation = False
                st.rerun()


def _render_review_stage(
    prepared: PreparedQuestionReviewedDemo,
    completed: CompletedQuestionReviewedDemo | None,
    view: QuestionReviewedViewModel,
) -> None:
    st.markdown('<div class="cpf-eyebrow">Review and select</div>', unsafe_allow_html=True)
    st.header(
        "Review the evidence, then confirm what should be compared",
        anchor="review",
    )
    st.write(
        "Inspection, classification, inclusion, and local evidence approval remain "
        "separate recorded boundaries."
    )
    _render_product_dashboard(view)
    candidate_ids = tuple(item.candidate_id for item in view.candidates)
    selected_id = st.session_state.cpf_question_candidate_id
    if selected_id not in candidate_ids:
        selected_id = candidate_ids[0]
        st.session_state.cpf_question_candidate_id = selected_id
    st.session_state.cpf_question_candidate_id = selected_id
    candidate = next(item for item in view.candidates if item.candidate_id == selected_id)
    with st.container(
        horizontal=True,
        horizontal_alignment="left",
        vertical_alignment="top",
        gap="large",
    ):
        main_panel = st.container(width=760)
        comparison_panel = st.container(width=360)
    with main_panel:
        if st.button("Back to candidates", key="back-to-candidates"):
            _set_question_stage("candidates")
            st.rerun()
        with st.container(border=True):
            st.subheader(candidate.title, anchor=False)
            st.markdown('<span class="cpf-badge">Possible match</span>', unsafe_allow_html=True)
            st.caption(
                "Recorded state: " + candidate.review_state.replace("_", " ").title()
            )
            if completed is not None:
                st.info(COMPLETED_RUN_READ_ONLY_MESSAGE)
            elif candidate.review_state == "discovered":
                st.subheader("1. Read evidence", anchor="review-read-evidence")
                st.write(
                    "Open the validated evidence summary before recording whether it supports "
                    "the question."
                )
                if st.button(
                    "Read evidence",
                    key=f"inspect-review-{candidate.candidate_id}",
                    type="primary",
                ):
                    _record_candidate_action(prepared, candidate.candidate_id, "inspect")
                    st.rerun()

            if candidate.review_state != "discovered":
                st.subheader("Evidence summary", anchor="review-evidence-summary")
                st.write(candidate.summary)
                st.markdown("**Signals found**")
                for signal in candidate.key_signals[:3]:
                    st.write(f"- {signal}")
                _render_parser_note_reference(
                    prepared.workspace.path,
                    candidate.parser_note_path,
                    label="Copy Parser note reference",
                )

            if completed is None and candidate.review_state == "inspected":
                st.subheader(
                    "2. Does this support the question?",
                    anchor="review-support-decision",
                )
                with st.form(f"classify-{candidate.candidate_id}"):
                    rationale = st.text_input(
                        "Optional review rationale",
                        value="",
                        key=f"rationale-{candidate.candidate_id}",
                    )
                    supports = st.form_submit_button(
                        "Yes, it supports the question",
                        type="primary",
                    )
                    does_not_support = st.form_submit_button(
                        "No, it does not support the question"
                    )
                if supports or does_not_support:
                    _record_candidate_action(
                        prepared,
                        candidate.candidate_id,
                        "classify",
                        classification="relevant" if supports else "not_relevant",
                        rationale=rationale or None,
                    )
                    st.rerun()

            if completed is None and candidate.review_state == "classified":
                if candidate.classification in {"relevant", "partially_relevant"}:
                    st.subheader(
                        "3. Include it in the comparison?",
                        anchor="review-comparison-decision",
                    )
                    st.write("Relevant, not included")
                    with st.container(horizontal=True):
                        if st.button(
                            "Include in comparison",
                            key=f"select-{candidate.candidate_id}",
                            type="primary",
                        ):
                            _record_candidate_action(prepared, candidate.candidate_id, "select")
                            st.rerun()
                        if st.button(
                            "Leave out for now",
                            key=f"leave-out-{candidate.candidate_id}",
                        ):
                            _show_next_discovered_candidate(view, candidate.candidate_id)
                else:
                    st.info(
                        "Recorded as not supporting this question. It is not included in the "
                        "comparison set."
                    )
            elif candidate.review_state == "selected":
                st.success("Included in the comparison. Inclusion is not local evidence approval.")
            elif candidate.review_state == "rejected":
                st.warning("This recorded decision is rejected and excluded from comparison.")

            if completed is None and candidate.review_state in {
                "classified",
                "selected",
                "rejected",
            }:
                with st.expander("Change recorded decision", expanded=False):
                    if candidate.review_state == "classified":
                        if st.button("Reject", key=f"reject-{candidate.candidate_id}"):
                            _reject_candidate(prepared, candidate)
                    else:
                        if st.button("Reopen", key=f"reopen-{candidate.candidate_id}"):
                            _record_candidate_action(prepared, candidate.candidate_id, "reopen")
                            st.rerun()

            with st.expander("Full traceability", expanded=False):
                _render_candidate_traceability(prepared, candidate)

    with comparison_panel:
        with st.container(border=True):
            st.subheader("Comparison set", anchor="review-comparison-set")
            st.write(
                f"Reviewed {view.comparison_set.reviewed_count} of "
                f"{view.comparison_set.total_candidate_count}"
            )
            st.write(
                f"Comparison set: {view.comparison_set.selected_count} conversation"
                f"{'s' if view.comparison_set.selected_count != 1 else ''}"
            )
            if view.comparison_set.selected_titles:
                for title in view.comparison_set.selected_titles:
                    st.write(f"- {title}")
            next_candidate_id = _next_discovered_candidate_id(view, candidate.candidate_id)
            if completed is None and next_candidate_id is not None:
                if st.button("Review next conversation", key="review-next-conversation"):
                    _show_next_discovered_candidate(view, candidate.candidate_id)

            st.subheader(
                "Confirm the comparison set",
                anchor="review-confirm-comparison-set",
            )
            st.write(view.comparison_set.explanation)
            st.caption(
                "Confirmation freezes the selected evidence for this run and records explicit "
                "local-analysis approval. It does not approve a workflow."
            )
            if completed is not None:
                st.info(COMPLETED_RUN_READ_ONLY_MESSAGE)
            elif not view.comparison_set.can_confirm:
                st.warning("No conversation is included yet, so there is nothing to confirm.")
            elif st.button(
                view.comparison_set.confirm_label,
                type="primary",
                key="approve-reviewed-core",
            ):
                _confirm_comparison_set()
    _render_reset_controls(view)


def _render_no_pattern_result(view: QuestionReviewedViewModel) -> None:
    if view.selected_candidate_count == 1:
        st.header("Not enough conversations to detect a pattern", anchor="pattern")
        st.write(
            "This confirmed set contains one conversation, so there is no "
            "cross-conversation comparison from which to establish recurrence."
        )
    else:
        st.header("No recurring pattern found", anchor="pattern")
        st.write(
            "The confirmed comparison set did not show a stable repeated structure "
            "across the reviewed conversations."
        )
    columns = st.columns(3)
    columns[0].metric("Confirmed conversations", view.selected_candidate_count)
    columns[1].metric("Recurring patterns", 0)
    columns[2].metric("Proposed workflows", 0)
    if st.button("Return to review", key="no-pattern-return-review"):
        _set_question_stage("review")
        st.rerun()
    if st.button("Inspect selected evidence", key="no-pattern-inspect"):
        selected = next(
            item for item in view.candidates if item.review_state == "selected"
        )
        st.session_state.cpf_question_candidate_id = selected.candidate_id
        _set_question_stage("review")
        st.rerun()
    if st.button("Start a new demo", key="no-pattern-new-demo"):
        _set_question_stage("question")
        st.rerun()
    if st.button("View workflow conclusion", key="no-pattern-workflow"):
        _set_question_stage("workflow")
        st.rerun()


def _render_pattern_stage(
    prepared: PreparedQuestionReviewedDemo,
    view: QuestionReviewedViewModel,
) -> None:
    st.markdown('<div class="cpf-eyebrow cpf-gold">Pattern</div>', unsafe_allow_html=True)
    if not view.patterns:
        _render_product_dashboard(view)
        _render_no_pattern_result(view)
        return
    pattern = view.patterns[0]
    _render_product_dashboard(view)
    st.header("Recurring pattern found", anchor="pattern")
    st.write(pattern.summary)
    st.subheader(pattern.title, anchor=False)
    columns = st.columns(2)
    columns[0].metric("Reviewed conversations", pattern.distinct_conversation_count)
    columns[1].metric("Supporting occurrences", len(pattern.occurrence_ids))
    with st.container(border=True):
        st.markdown(f"**Pattern status** · {pattern.confidence_label}")
    st.subheader("What repeats", anchor="pattern-what-repeats")
    for index, gesture in enumerate(pattern.shared_gestures, start=1):
        st.write(f"{index}. {gesture}")
    if view.workflows:
        st.subheader("Based on this evidence", anchor="pattern-evidence")
        for evidence in view.workflows[0].evidence:
            with st.container(border=True):
                st.subheader(evidence.conversation_title, anchor=False)
                st.write(evidence.summary)
                st.text(f"Main signal: {evidence.primary_signal}")
                _render_parser_note_reference(
                    prepared.workspace.path,
                    evidence.parser_note_path,
                    label="Copy Parser note reference",
                )
                with st.expander("View occurrence traceability", expanded=False):
                    st.text(f"occurrence_id: {evidence.occurrence_id}")
                    st.write("Evidence references", list(evidence.evidence_refs))
                    st.write("Message references", list(evidence.message_refs))
    if view.assessments:
        assessment = view.assessments[0]
        st.subheader("Assessment", anchor="pattern-assessment")
        st.markdown(
            f"**Recommended route: {assessment.route_label}**  \n"
            f"**Status: {assessment.status_label}**"
        )
        st.write(assessment.summary)
        st.markdown("**Important limits**")
        st.markdown("\n".join(f"- {item}" for item in assessment.uncertainties))
        with st.expander("See assessment traceability", expanded=False):
            st.text(f"assessment_id: {assessment.assessment_id}")
            st.text(f"pattern_id: {assessment.pattern_id}")
            st.write(assessment.rationale)
    if st.button("View workflow result", type="primary"):
        _set_question_stage("workflow")
        st.rerun()
    with st.expander("See pattern traceability", expanded=False):
        st.text(f"pattern_id: {pattern.pattern_id}")
        st.write("occurrence_ids", list(pattern.occurrence_ids))
        st.subheader("Determinism and provenance", anchor="pattern-provenance")
        _render_pairs(view.hashes)
        _render_pairs(view.versions)


def _render_run_complete_actions(*, workflow_created: bool) -> None:
    st.markdown("### Run complete")
    if workflow_created:
        st.write(
            "This run ended with a workflow proposal. No workflow has been approved or "
            "saved in this product slice."
        )
    else:
        st.write(
            "This run ended without a workflow proposal. No workflow has been approved or "
            "saved in this product slice."
        )
    with st.container(horizontal=True):
        if st.button("Start a new question", key="workflow-new-question"):
            _set_question_stage("question")
            st.rerun()
        if st.button("Review this run", key="workflow-review-run"):
            _set_question_stage("review")
            st.rerun()


def _render_workflow_stage(view: QuestionReviewedViewModel) -> None:
    st.markdown('<div class="cpf-eyebrow cpf-gold">Workflow</div>', unsafe_allow_html=True)
    if not view.workflows:
        _render_product_dashboard(view)
        st.header("No workflow proposal", anchor="workflow")
        if view.selected_candidate_count == 1:
            st.write(
                "A single confirmed conversation cannot establish the recurring pattern "
                "required for a workflow proposal."
            )
        elif not view.patterns:
            st.write(
                "No stable recurring pattern was found, so there is no assessed basis for "
                "a workflow proposal."
            )
        else:
            st.write(dict(view.empty_states)["workflow"])
        _render_run_complete_actions(workflow_created=False)
        return
    _render_product_dashboard(view)
    workflow = view.workflows[0]
    st.header("Workflow proposal", anchor="workflow")
    st.markdown('<span class="cpf-badge">Proposal only</span>', unsafe_allow_html=True)
    st.write(
        "This proposal was derived from the recurring pattern in this run. Nothing is "
        "approved, saved, installed, or exported here."
    )
    st.subheader(workflow.title, anchor=False)
    st.subheader("Plain-language summary", anchor="workflow-summary")
    st.write(workflow.plain_language_summary)
    st.subheader("Suggested sequence", anchor="workflow-sequence")
    for index, description in enumerate(workflow.suggested_sequence, start=1):
        st.write(f"{index}. {description}")
    st.subheader("Goal", anchor="workflow-goal")
    st.write(workflow.goal)
    st.subheader("Inputs", anchor="workflow-inputs")
    st.markdown("\n".join(f"- {item}" for item in workflow.inputs))
    st.subheader("Steps", anchor="workflow-steps")
    for index, step in enumerate(workflow.steps, start=1):
        st.markdown(f"**{index}. {step.action}**")
        st.write(step.description)
    st.subheader("Controls", anchor="workflow-controls")
    st.markdown("\n".join(f"- {item}" for item in workflow.constraints))
    st.subheader("Outputs", anchor="workflow-outputs")
    st.markdown("\n".join(f"- {item}" for item in workflow.outputs))
    st.subheader("Built from this evidence", anchor="workflow-evidence")
    st.write(f"{len(workflow.evidence)} reviewed conversations")
    st.write(f"{len(workflow.evidence)} comparable occurrences")
    st.write("1 recurring pattern")
    with st.expander("See workflow traceability", expanded=False):
        st.text(f"workflow_id: {workflow.workflow_id}")
        st.text(f"pattern_id: {workflow.pattern_id}")
        st.text(f"assessment_id: {workflow.assessment_id}")
        st.text(f"status: {workflow.status}")
        st.write("Raw inputs", list(workflow.raw_inputs))
        st.write("Raw outputs", list(workflow.raw_outputs))
        for evidence in workflow.evidence:
            st.text(f"occurrence_id: {evidence.occurrence_id}")
            st.write("Evidence references", list(evidence.evidence_refs))
            st.write("Message references", list(evidence.message_refs))
        for step in workflow.steps:
            st.text(f"step_action: {step.raw_action}")
            st.text(f"execution_mode: {step.raw_execution_mode}")
            st.text(f"step_source: {step.raw_source}")
        st.write("Technical constraints", list(workflow.raw_constraints))
        _render_pairs(view.statuses)
        _render_pairs(view.hashes)
        _render_pairs(view.versions)
    _render_run_complete_actions(workflow_created=True)


def _render_question_mode() -> None:
    prepared = st.session_state.cpf_question_prepared
    completed = st.session_state.cpf_question_completed
    view = _question_view()
    _render_question_navigation(view)
    notice = st.session_state.get("cpf_question_action_notice")
    if notice:
        st.info(notice)
        st.session_state.cpf_question_action_notice = None
    source = view.source_context if view is not None else initial_source_context()
    _render_source_context(source)
    stage = _canonical_question_stage(st.session_state.get("cpf_question_stage"))
    st.session_state.cpf_question_stage = stage
    if stage == "question" or prepared is None:
        _render_question_stage(source)
    elif stage == "candidates":
        _render_candidates_stage(prepared, view, read_only=completed is not None)
    elif stage == "review":
        _render_review_stage(prepared, completed, view)
    elif stage == "pattern":
        _render_pattern_stage(prepared, view)
    elif stage == "workflow":
        _render_workflow_stage(view)
    _render_analysis_lineage(view)


def _render_corpus_mode() -> None:
    if st.button(CORPUS_RUN_BUTTON, type="primary"):
        if st.session_state.cpf_demo_view is None:
            try:
                result, view = _run_public_fixture()
            except RuntimeError as error:
                st.error(str(error))
            else:
                st.session_state.cpf_demo_result = result
                st.session_state.cpf_demo_view = view
                st.session_state.cpf_pipeline_run_count += 1
    if st.session_state.cpf_demo_view is None:
        st.caption("No corpus result has been calculated. The fixture is read only after the button is clicked.")
    else:
        _render_corpus_result(st.session_state.cpf_demo_view)


def _initialize_state() -> None:
    defaults = {
        "cpf_demo_view": None,
        "cpf_demo_result": None,
        "cpf_pipeline_run_count": 0,
        "cpf_question_temp": None,
        "cpf_question_prepared": None,
        "cpf_question_completed": None,
        "cpf_question_scan_count": 0,
        "cpf_question_stage": "question",
        "cpf_question_step_selector": "Question",
        "cpf_question_step_sync_required": False,
        "cpf_question_candidate_id": None,
        "cpf_question_reset_confirmation": False,
        "cpf_question_change_requested": False,
        "cpf_question_archived_runs": [],
        "cpf_question_action_notice": None,
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def main() -> None:
    st.set_page_config(page_title="Conversation Pattern Forge", layout="wide")
    _apply_product_style()
    st.title("Conversation Pattern Forge")
    st.caption("by HK.ai STUDIO · public synthetic product demonstration")
    _initialize_state()
    mode = st.segmented_control(
        "Demo mode",
        (QUESTION_MODE, CORPUS_MODE),
        default=QUESTION_MODE,
        key="cpf_demo_mode",
    )
    if mode == CORPUS_MODE:
        _render_corpus_mode()
    else:
        _render_question_mode()


if __name__ == "__main__":
    main()
