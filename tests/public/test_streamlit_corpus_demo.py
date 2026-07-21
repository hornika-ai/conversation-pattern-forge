import importlib
import sys
from dataclasses import replace

from streamlit.testing.v1 import AppTest

from conversation_pattern_forge.adapters.parser_pack_v5 import (
    ADAPTER_VERSION,
    adapt_public_parser_shaped_pack,
)
from conversation_pattern_forge.corpus_discovery_pipeline import run_corpus_discovery
from conversation_pattern_forge.ui.demo_view_model import build_demo_view_model


APP = "src/conversation_pattern_forge/ui/streamlit_app.py"


def _view(root_dir):
    pack = adapt_public_parser_shaped_pack(
        root_dir / "fixtures/synthetic/parser_pattern_discovery_pack"
    )
    result = run_corpus_discovery(
        pack,
        repository_root=root_dir,
        adapter_version=ADAPTER_VERSION,
        approved_at="2026-07-19T00:00:00Z",
        segmentation_version="1.0.0",
    )
    return result, build_demo_view_model(result)


def test_import_alone_does_not_execute_pipeline(monkeypatch):
    import conversation_pattern_forge.corpus_discovery_pipeline as pipeline

    monkeypatch.setattr(
        pipeline,
        "run_corpus_discovery",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("pipeline executed")),
    )
    sys.modules.pop("conversation_pattern_forge.ui.streamlit_app", None)
    importlib.import_module("conversation_pattern_forge.ui.streamlit_app")


def test_initial_screen_then_click_renders_exact_read_only_demo():
    at = AppTest.from_file(APP).run()
    at.segmented_control[0].set_value("Advanced diagnostics").run()
    assert len(at.button) == 1
    assert at.button[0].label == "Run synthetic corpus discovery"
    assert len(at.tabs) == 0
    assert at.session_state["cpf_pipeline_run_count"] == 0

    at.button[0].click().run()

    assert [tab.label for tab in at.tabs] == [
        "Corpus",
        "Patterns & evidence",
        "Assessment",
        "Workflow proposal",
        "Determinism",
    ]
    assert [(item.label, item.value) for item in at.metric] == [
        ("Frozen conversations", "3"),
        ("Episodes", "2"),
        ("ComparableOccurrences", "2"),
        ("RecurringPatterns", "1"),
        ("PatternAssessments", "1"),
        ("WorkflowCandidates", "1"),
    ]
    visible = "\n".join(str(item.value) for item in (*at.text, *at.markdown, *at.info))
    for term in (
        "diagnostic and non-filtering",
        "configured_gesture_template",
        "proposal_only",
        "not approved",
        "evidence_occurrence_ids",
        "provider_call_performed: false",
    ):
        assert term in visible
    assert at.session_state["cpf_pipeline_run_count"] == 1

    at.run()
    assert at.session_state["cpf_pipeline_run_count"] == 1
    assert len(at.tabs) == 5


def test_safe_demo_refusal_happens_before_result(monkeypatch):
    monkeypatch.setenv("SAFE_DEMO_MODE", "0")
    at = AppTest.from_file(APP).run()
    at.segmented_control[0].set_value("Advanced diagnostics").run()
    at.button[0].click().run()

    assert len(at.error) == 1
    assert "Safe demo mode is required" in at.error[0].value
    assert at.session_state["cpf_pipeline_run_count"] == 0
    assert at.session_state["cpf_demo_result"] is None


def test_empty_states_render_without_exception(root_dir):
    result, view = _view(root_dir)
    empty = replace(view, patterns=(), assessments=(), workflows=())
    at = AppTest.from_file(APP)
    at.session_state["cpf_demo_view"] = empty
    at.session_state["cpf_demo_result"] = result
    at.session_state["cpf_pipeline_run_count"] = 1
    at.run()
    at.segmented_control[0].set_value("Advanced diagnostics").run()

    values = [item.value for item in at.info]
    assert "No recurring pattern was detected." in values
    assert "No eligible pattern assessment is available." in values
    assert "No WorkflowCandidate proposal is available." in values


def test_view_and_result_hash_are_stable(root_dir):
    first_result, first_view = _view(root_dir)
    second_result, second_view = _view(root_dir)
    assert first_result.result_hash == second_result.result_hash
    assert first_view == second_view


def test_multi_step_workflow_renders_constraints_once(root_dir):
    result, _ = _view(root_dir)
    workflow = result.workflows[0]
    second_step = workflow.steps[0].model_copy(
        update={"step_id": "step-02-draft-instruction", "sequence": 2}
    )
    two_step = type(workflow).model_validate(
        {
            **workflow.to_dict(),
            "steps": [
                workflow.steps[0].model_dump(mode="json"),
                second_step.model_dump(mode="json"),
            ],
        }
    )
    view = build_demo_view_model(replace(result, workflows=(two_step,)))
    at = AppTest.from_file(APP)
    at.session_state["cpf_demo_view"] = view
    at.session_state["cpf_demo_result"] = result
    at.session_state["cpf_pipeline_run_count"] = 1
    at.run()
    at.segmented_control[0].set_value("Advanced diagnostics").run()

    rendered = "\n".join(str(item.value) for item in (*at.text, *at.markdown))
    payloads = "\n".join(str(item.value) for item in at.json)
    assert rendered.count("Constraints") == 1
    for constraint in workflow.constraints:
        assert payloads.count(constraint) == 1
    assert len(view.workflows[0].steps) == 2
