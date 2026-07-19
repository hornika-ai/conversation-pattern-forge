import importlib
import subprocess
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

    values = [item.value for item in at.info]
    assert "No recurring pattern was detected." in values
    assert "No eligible pattern assessment is available." in values
    assert "No WorkflowCandidate proposal is available." in values


def test_view_and_result_hash_are_stable(root_dir):
    first_result, first_view = _view(root_dir)
    second_result, second_view = _view(root_dir)
    assert first_result.result_hash == second_result.result_hash
    assert first_view == second_view


def test_core_contract_files_match_audited_base(root_dir):
    paths = (
        "src/conversation_pattern_forge/corpus_discovery_pipeline.py",
        "src/conversation_pattern_forge/core/workflow.py",
        "src/conversation_pattern_forge/core/assessment.py",
        "src/conversation_pattern_forge/privacy/frozen_slice.py",
    )
    for path in paths:
        committed = subprocess.run(
            ["git", "show", f"2042fd93f3d4ce523d3b1cbd93b9213cb2452d6a:{path}"],
            cwd=root_dir,
            check=True,
            capture_output=True,
        ).stdout
        assert (root_dir / path).read_bytes() == committed
