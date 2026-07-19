import json
from dataclasses import replace

import pytest
from pydantic import ValidationError

from conversation_pattern_forge.adapters.schema_guard import validate_project_schema
from conversation_pattern_forge.assessment_milestone import (
    rendered_assessment_outputs,
    run_assessment_milestone,
)
from conversation_pattern_forge.core.assessment import (
    VersionedPatternAssessment,
    assess_pattern,
)
from conversation_pattern_forge.core.occurrences import ComparableOccurrence
from conversation_pattern_forge.core.patterns import RecurringPattern
from conversation_pattern_forge.core.workflow import COMPONENT_STATUS as WORKFLOW_STATUS


def load_inputs(root_dir):
    pattern_value = json.loads(
        (root_dir / "fixtures/synthetic/recurring_patterns.jsonl").read_text().strip()
    )
    pattern = RecurringPattern(**pattern_value)
    occurrences = tuple(
        ComparableOccurrence.from_dict(json.loads(line))
        for line in (root_dir / "fixtures/synthetic/comparable_occurrences.jsonl")
        .read_text()
        .splitlines()
    )
    rules = json.loads((root_dir / "configs/assessment_rules.v1.json").read_text())
    return pattern, occurrences, rules


def test_actual_assessment_is_synthetic_proposed_and_schema_valid(root_dir):
    result = run_assessment_milestone(root_dir)
    assessment = result.assessments[0]
    schema = json.loads(
        (root_dir / "schemas/pattern_assessment.schema.json").read_text()
    )

    assert assessment.primary_route == "workflow"
    assert assessment.status == "proposed"
    assert assessment.provider == "synthetic_fixture"
    assert assessment.model is None
    assert assessment.assessment_facets == ()
    assert assessment.parameters["provider_call_performed"] is False
    assert assessment.structured_response["shared_guided_gestures"] == [
        "draft_instruction"
    ]
    assert len(assessment.uncertainties) == 3
    validate_project_schema(assessment.to_dict(), schema)


def test_assessment_is_reproducible_with_occurrence_mapping_order_changes(root_dir):
    pattern, occurrences, rules = load_inputs(root_dir)
    forward = {item.occurrence_id: item for item in occurrences}
    reverse = {item.occurrence_id: item for item in reversed(occurrences)}

    assert assess_pattern(pattern, forward, rules=rules) == assess_pattern(
        pattern, reverse, rules=rules
    )


def test_insufficient_shared_gesture_routes_to_unknown(root_dir):
    pattern, occurrences, rules = load_inputs(root_dir)
    by_id = {item.occurrence_id: item for item in occurrences}
    unsupported = replace(
        pattern,
        pattern_id="pattern-synthetic-unsupported",
        occurrence_ids=(
            "occurrence-syn-conv-001-001",
            "occurrence-syn-conv-002-001",
        ),
        input_hash="sha256:" + "1" * 64,
    )

    assessment = assess_pattern(unsupported, by_id, rules=rules)

    assert assessment.primary_route == "unknown"
    assert assessment.structured_response["shared_guided_gestures"] == []
    assert assessment.structured_response["rule_checks"][
        "minimum_shared_guided_gestures"
    ] is False


def test_pydantic_contract_rejects_false_synthetic_model_claim(root_dir):
    assessment = run_assessment_milestone(root_dir).assessments[0]
    value = {**assessment.to_dict(), "model": "claimed-model"}

    with pytest.raises(ValidationError, match="cannot claim a model"):
        VersionedPatternAssessment.model_validate(value)


def test_pydantic_contract_requires_two_unique_supporting_occurrences(root_dir):
    assessment = run_assessment_milestone(root_dir).assessments[0]
    too_few = {
        **assessment.to_dict(),
        "supporting_occurrence_ids": ["occurrence-only-one"],
    }
    duplicate = {
        **assessment.to_dict(),
        "supporting_occurrence_ids": ["occurrence-a", "occurrence-a"],
    }

    with pytest.raises(ValidationError):
        VersionedPatternAssessment.model_validate(too_few)
    with pytest.raises(ValidationError, match="must be unique"):
        VersionedPatternAssessment.model_validate(duplicate)


def test_assessment_does_not_approve_workflow(root_dir):
    assessment = run_assessment_milestone(root_dir).assessments[0]

    assert assessment.primary_route == "workflow"
    assert assessment.status != "approved"
    assert WORKFLOW_STATUS == "implemented_synthetic_corpus_discovery"


def test_checked_in_assessment_outputs_match_fresh_render(root_dir):
    result = run_assessment_milestone(root_dir)
    fixture_dir = root_dir / "fixtures/synthetic"

    assert result.source_pattern_hash == (
        "sha256:7a85d19887ea53d173c0c3381ad03ac38fddb55d29f1df8edd27ab5dff593c38"
    )
    for name, expected in rendered_assessment_outputs(result).items():
        assert (fixture_dir / name).read_text(encoding="utf-8") == expected


def test_assessment_milestone_rejects_tampered_pattern_hash(root_dir, tmp_path):
    fixture_dir = tmp_path / "fixtures/synthetic"
    config_dir = tmp_path / "configs"
    fixture_dir.mkdir(parents=True)
    config_dir.mkdir()
    for name in (
        "recurring_patterns.jsonl",
        "comparable_occurrences.jsonl",
        "pattern_detection_summary.json",
    ):
        (fixture_dir / name).write_text(
            (root_dir / "fixtures/synthetic" / name).read_text(),
            encoding="utf-8",
        )
    summary_path = fixture_dir / "pattern_detection_summary.json"
    summary = json.loads(summary_path.read_text())
    summary["pattern_hash"] = "sha256:" + "0" * 64
    summary_path.write_text(json.dumps(summary), encoding="utf-8")
    (config_dir / "assessment_rules.v1.json").write_text(
        (root_dir / "configs/assessment_rules.v1.json").read_text(),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="RecurringPattern hash mismatch"):
        run_assessment_milestone(tmp_path)
