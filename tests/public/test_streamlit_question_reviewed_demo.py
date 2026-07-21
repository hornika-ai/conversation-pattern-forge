from __future__ import annotations

import importlib
import sys

from streamlit.testing.v1 import AppTest


APP = "src/conversation_pattern_forge/ui/streamlit_app.py"


def _button(at: AppTest, label: str, index: int = 0):
    return [item for item in at.button if item.label == label][index]


def _rendered(at: AppTest) -> str:
    collections = (
        at.title,
        at.header,
        at.subheader,
        at.text,
        at.markdown,
        at.caption,
        at.info,
        at.success,
        at.warning,
        at.code,
    )
    return "\n".join(str(item.value) for collection in collections for item in collection)


def _prepare(at: AppTest, *, question_index: int = 0) -> AppTest:
    question = next(
        item for item in at.selectbox if item.label == "Demo question"
    )
    question.select(question.options[question_index])
    _button(at, "Find candidate conversations").click().run()
    return at


def _review_visible_candidate(at: AppTest) -> AppTest:
    if any(item.label == "Review conversation" for item in at.button):
        _button(at, "Review conversation").click().run()
    _button(at, "Read evidence").click().run()
    _button(at, "Yes, it supports the question").click().run()
    _button(at, "Include in comparison").click().run()
    return at


def _review_next_candidate(at: AppTest) -> AppTest:
    _button(at, "Review next conversation").click().run()
    _button(at, "Read evidence").click().run()
    _button(at, "Yes, it supports the question").click().run()
    _button(at, "Include in comparison").click().run()
    return at


def test_import_and_initial_product_screen_do_not_materialize_or_scan(monkeypatch):
    import conversation_pattern_forge.question_reviewed_product_demo as product_demo

    def forbidden(*args, **kwargs):
        raise AssertionError("materialization or scan executed before user action")

    monkeypatch.setattr(product_demo, "materialize_public_demo_workspace", forbidden)
    sys.modules.pop("conversation_pattern_forge.ui.streamlit_app", None)
    importlib.import_module("conversation_pattern_forge.ui.streamlit_app")
    at = AppTest.from_file(APP).run()

    assert not at.exception
    assert at.title[0].value == "Conversation Pattern Forge"
    assert "by HK.ai STUDIO" in at.caption[0].value
    assert at.segmented_control[0].value == "Question-reviewed workflow"
    assert at.segmented_control[1].value == "Question"
    assert tuple(at.segmented_control[1].options) == ("Question",)
    assert len(at.tabs) == 0
    assert [item.label for item in at.button] == ["Find candidate conversations"]
    question_selectors = [
        item for item in at.selectbox if item.label == "Demo question"
    ]
    assert len(question_selectors) == 1
    assert tuple(question_selectors[0].options) == (
        "Find reusable prompt drafting workflows",
        "Find synthetic prompt comparisons and renderer selection workflows",
    )
    assert not [
        item for item in at.text_input if item.label == "Demo question"
    ]
    rendered = _rendered(at)
    assert "What recurring way of working do you want to uncover?" in rendered
    assert "Source · Public synthetic Parser V1.4 demo pack · Prepared after you start" in rendered
    assert "a separate Parser prepares this corpus" in rendered
    assert "The conversations are synthetic" in rendered
    assert "Next: review which conversations actually support this question" in rendered
    assert "Analysis status · Waiting to start" in rendered
    assert "How this conversation corpus was prepared" in [
        item.label for item in at.expander
    ]
    assert "Step 1 of 5 · Question" in rendered
    assert "boundaries complete" not in rendered
    assert "Source corpus · Validated" not in rendered
    assert at.session_state["cpf_question_scan_count"] == 0


def test_candidate_cards_are_human_readable_with_traceability_on_demand():
    at = _prepare(AppTest.from_file(APP).run(), question_index=1)

    assert at.session_state["cpf_question_stage"] == "candidates"
    assert at.segmented_control[1].value == "Candidates"
    assert tuple(at.segmented_control[1].options) == (
        "Question",
        "Candidates",
        "Review",
    )
    assert [(item.label, item.value) for item in at.metric] == [
        ("Candidate conversations", "2"),
        ("Possible matches", "2"),
        ("Selected", "0"),
    ]
    assert [item.value for item in at.subheader] == ["Synthetic alpha", "Synthetic beta"]
    rendered = _rendered(at)
    for term in (
        "Conversations to review",
        "2 possible matches found",
        "Why this may help",
        "What we found",
        "Possible match",
        "Draft instructions",
        "Matches the selected question",
        "Source corpus · Validated Parser V1.4 pack · Public synthetic demo · "
        "2 conversations · Read-only",
        "Analysis status · 5/15 boundaries complete · Append-only review ledger",
    ):
        assert term in rendered
    assert [item.label for item in at.expander].count("Why this was retrieved") == 2
    assert [item.label for item in at.button].count("Review conversation") == 2
    assert all(not value.startswith("candidate-") for value in [item.value for item in at.subheader])
    assert "Open Parser note" not in rendered
    assert "file://" not in rendered
    assert "obsidian://" not in rendered.lower()
    assert "/private/tmp/" not in rendered


def test_opening_candidate_is_navigation_only_and_read_evidence_records_one_inspect():
    at = _prepare(AppTest.from_file(APP).run())
    prepared_before = at.session_state["cpf_question_prepared"]
    ledger_before = prepared_before.prepared.ledger

    _button(at, "Review conversation").click().run()
    assert at.session_state["cpf_question_stage"] == "review"
    assert at.session_state["cpf_question_prepared"].prepared.ledger == ledger_before
    assert "Read evidence" in [item.label for item in at.button]

    _button(at, "Read evidence").click().run()
    ledger_after = at.session_state["cpf_question_prepared"].prepared.ledger
    assert len(ledger_after.events) == 1
    assert ledger_after.events[0].action.value == "inspect"
    assert "Evidence summary" in _rendered(at)
    assert "Copy Parser note reference" in _rendered(at)


def test_review_choices_preserve_append_only_semantics_and_canonical_next_order():
    at = _prepare(AppTest.from_file(APP).run())
    first_candidate_id = at.session_state["cpf_question_prepared"].prepared.candidates[0].candidate_id
    second_candidate_id = at.session_state["cpf_question_prepared"].prepared.candidates[1].candidate_id
    _button(at, "Review conversation").click().run()
    assert at.session_state["cpf_question_candidate_id"] == first_candidate_id

    _button(at, "Read evidence").click().run()
    _button(at, "Yes, it supports the question").click().run()
    ledger_before_leave = at.session_state["cpf_question_prepared"].prepared.ledger
    assert [event.action.value for event in ledger_before_leave.events] == [
        "inspect",
        "classify",
    ]
    _button(at, "Leave out for now").click().run()
    assert at.session_state["cpf_question_candidate_id"] == second_candidate_id
    assert at.session_state["cpf_question_prepared"].prepared.ledger == ledger_before_leave

    _button(at, "Read evidence").click().run()
    _button(at, "No, it does not support the question").click().run()
    ledger_after_negative = at.session_state["cpf_question_prepared"].prepared.ledger
    assert [event.action.value for event in ledger_after_negative.events[-2:]] == [
        "inspect",
        "classify",
    ]
    assert ledger_after_negative.events[-1].classification.value == "not_relevant"
    rendered = _rendered(at)
    assert "not supporting this question" in rendered
    assert "Include in comparison" not in [item.label for item in at.button]
    assert "No conversation is included yet" in rendered
    assert "Confirm comparison set" not in [item.label for item in at.button]
    assert "Confirm this one-conversation set" not in [item.label for item in at.button]


def test_two_explicit_reviews_reach_pattern_and_read_only_workflow_once():
    at = _prepare(AppTest.from_file(APP).run(), question_index=1)
    _review_visible_candidate(at)
    _review_next_candidate(at)

    assert at.session_state["cpf_question_scan_count"] == 1
    assert [(item.label, item.value) for item in at.metric] == [
        ("Candidate conversations", "2"),
        ("Possible matches", "2"),
        ("Selected", "2"),
    ]
    assert "Comparison set: 2 conversations" in _rendered(at)
    _button(at, "Confirm comparison set").click().run()

    assert not at.exception
    assert at.session_state["cpf_question_stage"] == "pattern"
    assert at.session_state["cpf_question_scan_count"] == 1
    assert [(item.label, item.value) for item in at.metric[:4]] == [
        ("Evidence episodes", "2"),
        ("Comparable evidence", "2"),
        ("Recurring patterns", "1"),
        ("Proposed workflows", "1"),
    ]
    pattern_rendered = _rendered(at)
    for term in (
        "Recurring pattern found",
        "same structured work gesture across 2 reviewed conversations",
        "Reusable instruction-drafting workflow",
        "Assessment",
        "Recommended route: Reusable workflow",
    ):
        assert term in pattern_rendered
    assert "pattern-" not in [item.value for item in at.subheader]
    _button(at, "View workflow result").click().run()

    workflow_rendered = _rendered(at)
    for term in (
        "Workflow proposal",
        "Proposal only",
        "Plain-language summary",
        "Suggested sequence",
        "Goal",
        "Inputs",
        "Steps",
        "Controls",
        "Outputs",
        "Built from this evidence",
        "2 reviewed conversations",
        "2 comparable occurrences",
        "1 recurring pattern",
        "Run complete",
        "Nothing is approved, saved, installed, or exported here.",
        "Instruction context",
        "Draft instruction artifact",
        "Human review required before approval",
        "No provider calls",
    ):
        assert term in workflow_rendered
    assert not any(
        label in {"Approve workflow", "Export", "Write to Obsidian"}
        for label in [item.label for item in at.button]
    )
    assert at.session_state["cpf_question_scan_count"] == 1
    at.run()
    assert at.session_state["cpf_question_scan_count"] == 1


def test_one_selection_is_a_normal_non_result():
    at = _prepare(AppTest.from_file(APP).run())
    _review_visible_candidate(at)
    _button(at, "Confirm this one-conversation set").click().run()

    assert not at.exception
    assert at.session_state["cpf_question_stage"] == "pattern"
    rendered = _rendered(at)
    assert "Not enough conversations to detect a pattern" in rendered
    assert "no cross-conversation comparison" in rendered
    metrics = {(item.label, item.value) for item in at.metric}
    assert ("Confirmed conversations", "1") in metrics
    assert ("Recurring patterns", "0") in metrics
    assert ("Proposed workflows", "0") in metrics
    completed = at.session_state["cpf_question_completed"]
    assert completed.pattern_workflow.detection.patterns == ()
    assert completed.pattern_workflow.assessments == ()
    assert completed.pattern_workflow.workflows == ()
    assert {item.label for item in at.button} >= {
        "Return to review",
        "Inspect selected evidence",
        "Start a new demo",
        "View workflow conclusion",
    }

    completed_before = at.session_state["cpf_question_completed"]
    prepared_before = at.session_state["cpf_question_prepared"]
    ledger_before = prepared_before.prepared.ledger
    run_hash_before = completed_before.completed_run.prepared.manifest["run_hash"]
    _button(at, "Return to review").click().run()
    _button(at, "Back to candidates").click().run()

    assert [item.label for item in at.button].count("View evidence") == 2
    assert "This demo run is complete and read-only." in _rendered(at)
    _button(at, "View evidence", index=1).click().run()

    assert not at.exception
    assert "Synthetic beta" in [item.value for item in at.subheader]
    assert "This demo run is complete and read-only." in _rendered(at)
    assert "Start a new demo to review different evidence." in _rendered(at)
    mutating_actions = {
        "Read evidence",
        "Yes, it supports the question",
        "No, it does not support the question",
        "Include in comparison",
        "Reject",
        "Reopen",
    }
    assert not mutating_actions.intersection(item.label for item in at.button)
    assert at.session_state["cpf_question_prepared"].prepared.ledger == ledger_before
    completed_after = at.session_state["cpf_question_completed"]
    assert completed_after == completed_before
    assert completed_after.completed_run.prepared.manifest["run_hash"] == run_hash_before

    at.segmented_control[1].set_value("Workflow").run()
    workflow_rendered = _rendered(at)
    assert "No workflow proposal" in workflow_rendered
    assert "single confirmed conversation" in workflow_rendered
    assert "Run complete" in workflow_rendered
    assert "No workflow has been approved or saved" in workflow_rendered


def test_completed_navigation_is_read_only_and_does_not_rescan():
    at = _prepare(AppTest.from_file(APP).run(), question_index=1)
    _review_visible_candidate(at)
    _review_next_candidate(at)
    _button(at, "Confirm comparison set").click().run()
    scan_count = at.session_state["cpf_question_scan_count"]
    completed_before = at.session_state["cpf_question_completed"]
    ledger_before = at.session_state["cpf_question_prepared"].prepared.ledger

    _button(at, "View workflow result").click().run()
    _button(at, "Review this run").click().run()
    assert "This demo run is complete and read-only." in _rendered(at)
    assert at.session_state["cpf_question_scan_count"] == scan_count
    assert at.session_state["cpf_question_completed"] == completed_before
    assert at.session_state["cpf_question_prepared"].prepared.ledger == ledger_before
    mutating = {
        "Read evidence",
        "Yes, it supports the question",
        "No, it does not support the question",
        "Include in comparison",
        "Reject",
        "Reopen",
    }
    assert not mutating.intersection(item.label for item in at.button)

    at.segmented_control[1].set_value("Workflow").run()
    _button(at, "Start a new question").click().run()
    assert at.session_state["cpf_question_stage"] == "question"
    assert at.session_state["cpf_question_scan_count"] == scan_count
    assert at.session_state["cpf_question_completed"] == completed_before
    assert at.session_state["cpf_question_prepared"].prepared.ledger == ledger_before


def test_analysis_lineage_keeps_review_approval_core_and_assessment_boundaries_distinct():
    at = _prepare(AppTest.from_file(APP).run())
    rendered = _rendered(at)
    for label in (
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
    ):
        assert label in rendered
    assert "approved_for_local_analysis" in rendered
    assert "Conditional workflow proposal" in rendered
    assert "Pattern assessment" in rendered


def test_completed_run_domain_error_is_controlled_at_ui_boundary(monkeypatch):
    import conversation_pattern_forge.question_reviewed_product_demo as product_demo
    from conversation_pattern_forge.public_reviewed_core_slice import (
        PublicReviewedCoreSliceError,
    )

    def completed_run_error(*args, **kwargs):
        raise PublicReviewedCoreSliceError(
            "public_reviewed_core_slice:completed_core_run_is_immutable"
        )

    monkeypatch.setattr(product_demo, "record_question_review_event", completed_run_error)
    at = _prepare(AppTest.from_file(APP).run())
    ledger_before = at.session_state["cpf_question_prepared"].prepared.ledger
    _button(at, "Review conversation").click().run()
    _button(at, "Read evidence").click().run()

    assert not at.exception
    assert "This demo run is complete and read-only." in _rendered(at)
    assert at.session_state["cpf_question_prepared"].prepared.ledger == ledger_before


def test_invalid_step_selector_values_fall_back_without_attribute_error():
    from conversation_pattern_forge.ui.streamlit_app import (
        _canonical_question_stage,
    )

    for invalid in (None, "", "unknown-stage", object()):
        assert _canonical_question_stage(invalid, fallback="review") == "review"
        assert _canonical_question_stage(invalid, fallback=None) == "question"

    for invalid in (None, ""):
        at = AppTest.from_file(APP)
        at.session_state["cpf_question_stage"] = "question"
        at.session_state["cpf_question_step_selector"] = invalid
        at.run()
        assert not at.exception
        assert at.session_state["cpf_question_stage"] == "question"
        assert at.segmented_control[1].value == "Question"


def test_view_navigation_does_not_rewrite_ledger_and_reopen_is_append_only():
    at = _prepare(AppTest.from_file(APP).run())
    _review_visible_candidate(at)
    prepared_before = at.session_state["cpf_question_prepared"]
    events_before = prepared_before.prepared.ledger.events
    hash_before = prepared_before.prepared.ledger.ledger_hash

    _button(at, "Back to candidates").click().run()
    assert at.session_state["cpf_question_prepared"].prepared.ledger.events == events_before
    assert at.session_state["cpf_question_prepared"].prepared.ledger.ledger_hash == hash_before
    _button(at, "Review conversation").click().run()
    _button(at, "Reopen").click().run()

    reopened = at.session_state["cpf_question_prepared"].prepared.ledger
    assert reopened.events[:-1] == events_before
    assert reopened.events[-1].action.value == "reopen"
    assert reopened.ledger_hash != hash_before


def test_change_question_creates_new_run_without_rewriting_prior_ledger():
    at = _prepare(AppTest.from_file(APP).run())
    _review_visible_candidate(at)
    previous = at.session_state["cpf_question_prepared"]
    previous_events = previous.prepared.ledger.events
    previous_hash = previous.prepared.ledger.ledger_hash

    _button(at, "Change question").click().run()
    question = next(
        item for item in at.selectbox if item.label == "Demo question"
    )
    question.select(question.options[1])
    _button(at, "Start new demo with this question").click().run()

    assert at.session_state["cpf_question_scan_count"] == 2
    current = at.session_state["cpf_question_prepared"]
    assert current.prepared.request.human_request != previous.prepared.request.human_request
    assert current.prepared.ledger.events == ()
    archived = at.session_state["cpf_question_archived_runs"]
    assert len(archived) == 1
    assert archived[0][1].prepared.ledger.events == previous_events
    assert archived[0][1].prepared.ledger.ledger_hash == previous_hash


def test_safe_demo_refuses_before_materialization(monkeypatch):
    monkeypatch.setenv("SAFE_DEMO_MODE", "0")
    at = AppTest.from_file(APP).run()
    _button(at, "Find candidate conversations").click().run()
    assert len(at.error) == 1
    assert "Safe demo mode is required" in at.error[0].value
    assert at.session_state["cpf_question_scan_count"] == 0
    assert at.session_state["cpf_question_prepared"] is None
