import json

from conversation_pattern_forge.adapters.parser_pack_v5 import (
    ADAPTER_VERSION,
    adapt_public_parser_shaped_pack,
)
from conversation_pattern_forge.adapters.schema_guard import validate_project_schema
from conversation_pattern_forge.core.workflow import (
    derive_workflow_candidate,
    require_pattern_assessment_lineage,
)
from conversation_pattern_forge.corpus_discovery_pipeline import run_corpus_discovery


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


def test_workflow_candidate_has_exact_assessment_pattern_occurrence_lineage(root_dir):
    result = _result(root_dir)
    workflow = result.workflows[0]
    assessment = result.assessments[0]
    pattern = result.detection.patterns[0]
    schema = json.loads((root_dir / "schemas/workflow_candidate.schema.json").read_text())

    assert require_pattern_assessment_lineage(assessment) is assessment
    assert workflow.assessment_id == assessment.assessment_id
    assert workflow.source_pattern_id == pattern.pattern_id
    assert workflow.supporting_occurrence_ids == pattern.occurrence_ids
    assert workflow.status == "proposed"
    assert workflow.steps[0].step_source == "configured_gesture_template"
    assert workflow.steps[0].action == "draft_instruction"
    assert workflow.steps[0].evidence_occurrence_ids == pattern.occurrence_ids
    validate_project_schema(workflow.to_dict(), schema)


def test_non_workflow_or_missing_template_is_ineligible(root_dir):
    result = _result(root_dir)
    assessment = result.assessments[0]
    pattern = result.detection.patterns[0]
    occurrences = {item.occurrence_id: item for item in result.occurrences}
    rules = json.loads(
        (root_dir / "configs/workflow_derivation_rules.v1.json").read_text()
    )

    non_workflow = assessment.model_copy(update={"primary_route": "unknown"})
    routed = derive_workflow_candidate(
        non_workflow, pattern, occurrences, rules=rules
    )
    assert routed.candidate is None
    assert "route_is_workflow" in routed.ineligible_reasons

    missing_template_rules = {**rules, "gesture_templates": {}}
    missing_template = derive_workflow_candidate(
        assessment, pattern, occurrences, rules=missing_template_rules
    )
    assert missing_template.candidate is None
    assert "all_shared_gestures_templated" in missing_template.ineligible_reasons


def test_missing_or_wrong_occurrence_lineage_never_invents_steps(root_dir):
    result = _result(root_dir)
    assessment = result.assessments[0]
    pattern = result.detection.patterns[0]
    occurrences = {item.occurrence_id: item for item in result.occurrences}
    rules = json.loads(
        (root_dir / "configs/workflow_derivation_rules.v1.json").read_text()
    )
    occurrences.pop(assessment.supporting_occurrence_ids[0])

    derivation = derive_workflow_candidate(
        assessment, pattern, occurrences, rules=rules
    )

    assert derivation.candidate is None
    assert "all_supporting_occurrences_resolved" in derivation.ineligible_reasons
