from dataclasses import FrozenInstanceError, replace

import pytest

from conversation_pattern_forge.adapters.parser_pack_v5 import (
    ADAPTER_VERSION,
    adapt_public_parser_shaped_pack,
)
from conversation_pattern_forge.corpus_discovery_pipeline import run_corpus_discovery
from conversation_pattern_forge.ui.demo_view_model import build_demo_view_model


def _result(root_dir):
    pack = adapt_public_parser_shaped_pack(
        root_dir / "fixtures/synthetic/parser_pattern_discovery_pack"
    )
    return run_corpus_discovery(
        pack,
        repository_root=root_dir,
        adapter_version=ADAPTER_VERSION,
        approved_at="2026-07-19T00:00:00Z",
        segmentation_version="1.0.0",
    )


def test_view_model_is_immutable_and_maps_exact_public_counters(root_dir):
    view = build_demo_view_model(_result(root_dir))

    assert dict(view.counters) == {
        "Frozen conversations": 3,
        "Episodes": 2,
        "ComparableOccurrences": 2,
        "RecurringPatterns": 1,
        "PatternAssessments": 1,
        "WorkflowCandidates": 1,
    }
    assert view.banners == ("synthetic fixture", "deterministic", "safe demo", "no provider")
    assert len(view.retained_conversation_ids) == 3
    assert len(view.diagnostic_candidate_ids) == 3
    assert len(view.diagnostic_cluster_ids) == 2
    with pytest.raises(FrozenInstanceError):
        view.approval_scope = "changed"


def test_view_model_preserves_pattern_assessment_workflow_evidence_lineage(root_dir):
    result = _result(root_dir)
    view = build_demo_view_model(result)
    pattern = view.patterns[0]
    assessment = view.assessments[0]
    workflow = view.workflows[0]

    assert pattern.occurrence_ids == result.detection.patterns[0].occurrence_ids
    assert tuple(item.occurrence_id for item in pattern.evidence) == pattern.occurrence_ids
    assert assessment.pattern_id == pattern.pattern_id
    assert workflow.assessment_id == assessment.assessment_id
    assert workflow.pattern_id == pattern.pattern_id
    assert workflow.steps[0].evidence_occurrence_ids == pattern.occurrence_ids
    assert workflow.steps[0].source == "configured_gesture_template"
    assert workflow.steps[0].execution_mode == "proposal_only"
    assert workflow.constraints == result.workflows[0].constraints
    assert not hasattr(workflow.steps[0], "constraints")
    assert assessment.approval_label == workflow.approval_label == "not approved"
    assert all(item.message_refs and item.excerpts for item in pattern.evidence)


def test_view_model_has_explicit_empty_states(root_dir):
    result = _result(root_dir)
    empty_detection = replace(result.detection, patterns=())
    empty = replace(
        result,
        detection=empty_detection,
        assessments=(),
        workflow_derivations=(),
        workflows=(),
    )
    view = build_demo_view_model(empty)

    assert view.patterns == ()
    assert view.assessments == ()
    assert view.workflows == ()
    assert dict(view.empty_states) == {
        "patterns": "No recurring pattern was detected.",
        "assessment": "No eligible pattern assessment is available.",
        "workflow": "No WorkflowCandidate proposal is available.",
        "safe_demo": "Safe demo mode is required; no fixture was read.",
    }


def test_multi_step_workflow_constraints_are_projected_once_at_workflow_level(root_dir):
    result = _result(root_dir)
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

    assert len(view.workflows[0].steps) == 2
    assert view.workflows[0].constraints == workflow.constraints
    assert all(not hasattr(step, "constraints") for step in view.workflows[0].steps)
