import json
from dataclasses import replace
from pathlib import Path

from conversation_pattern_forge.adapters.schema_guard import validate_project_schema
from conversation_pattern_forge.core.occurrences import ComparableOccurrence
from conversation_pattern_forge.core.patterns import detect_recurring_patterns
from conversation_pattern_forge.pattern_milestone import rendered_pattern_outputs, run_pattern_milestone


ROOT = Path(__file__).resolve().parents[2]


def load_inputs():
    occurrences = tuple(
        ComparableOccurrence.from_dict(json.loads(line))
        for line in (ROOT / "fixtures/synthetic/comparable_occurrences.jsonl").read_text().splitlines()
    )
    similarity = json.loads((ROOT / "configs/pattern_similarity.v1.json").read_text())
    policy = json.loads((ROOT / "configs/detection_policy.v1.json").read_text())
    return occurrences, similarity, policy


def test_recurrence_requires_distinct_conversations_and_recorded_thresholds():
    policy = json.loads((ROOT / "configs/detection_policy.v1.json").read_text())
    assert policy["minimum_distinct_conversations"] >= 2
    assert policy["minimum_shared_dimensions"] >= 2
    assert 0 < policy["pattern_similarity_threshold"] <= 1


def test_pattern_weights_are_complete_versioned_and_normalized():
    _, similarity, _ = load_inputs()

    assert similarity["version"] == "1.0.0"
    assert sum(similarity["weights"].values()) == 1.0
    assert similarity["eligibility"] == {
        "require_workflow_signal": True,
        "exclude_unmapped": True,
    }


def test_pattern_detection_is_reproducible_and_input_order_independent():
    occurrences, similarity, policy = load_inputs()

    first = detect_recurring_patterns(
        occurrences,
        similarity_config=similarity,
        detection_policy=policy,
    )
    second = detect_recurring_patterns(
        tuple(reversed(occurrences)),
        similarity_config=similarity,
        detection_policy=policy,
    )

    assert first == second
    assert len(first.patterns) == 1
    assert first.patterns[0].occurrence_ids == (
        "occurrence-syn-conv-001-001",
        "occurrence-syn-conv-003-001",
    )


def test_pairwise_reasons_threshold_and_tie_breaker_are_inspectable():
    result = run_pattern_milestone(ROOT)
    comparisons = result.detection.comparisons
    qualifying = [item for item in comparisons if item.qualifies]

    assert [item.score for item in comparisons] == [0.569581, 0.798439, 0.542077]
    assert len(qualifying) == 1
    assert qualifying[0].component_scores["shared_guided_gesture"] == 1.0
    pattern = result.detection.patterns[0]
    assert pattern.thresholds["pattern_similarity_threshold"] == 0.72
    assert pattern.thresholds["minimum_shared_dimensions"] == 2
    assert pattern.thresholds["tie_breaker"] == "pseudonymous_conversation_id_ascending"
    assert pattern.thresholds["supporting_pairs"][0]["score"] == 0.798439


def test_unmapped_non_workflow_occurrence_is_ineligible_not_silently_dropped():
    result = run_pattern_milestone(ROOT)

    assert result.detection.ineligible_reasons == {
        "occurrence-syn-conv-005-001": (
            "workflow_signal_required",
            "unmapped_excluded",
        )
    }


def test_same_conversation_cannot_establish_recurrence():
    occurrences, similarity, policy = load_inputs()
    source = occurrences[0]
    duplicate = replace(
        source,
        occurrence_id="occurrence-same-conversation-002",
        episode_id="episode-same-conversation-002",
    )

    result = detect_recurring_patterns(
        (source, duplicate),
        similarity_config=similarity,
        detection_policy=policy,
    )

    assert result.patterns == ()
    assert result.comparisons[0].qualifies is False


def test_shared_structure_without_shared_guided_gesture_is_not_recurrence():
    occurrences, similarity, policy = load_inputs()
    left = occurrences[0]
    right_features = {**left.normalized_features, "work_gesture_set": ["inspect_result"]}
    right = replace(
        left,
        occurrence_id="occurrence-syn-conv-099-001",
        episode_id="episode-syn-conv-099-001",
        pseudonymous_conversation_id="syn-conv-099",
        normalized_features=right_features,
    )

    result = detect_recurring_patterns(
        (left, right),
        similarity_config=similarity,
        detection_policy=policy,
    )

    assert result.patterns == ()
    assert result.comparisons[0].component_scores["shared_guided_gesture"] == 0.0


def test_higher_threshold_removes_pattern_without_changing_occurrences():
    occurrences, similarity, policy = load_inputs()
    stricter_policy = {**policy, "pattern_similarity_threshold": 0.9}

    result = detect_recurring_patterns(
        occurrences,
        similarity_config=similarity,
        detection_policy=stricter_policy,
    )

    assert result.patterns == ()
    assert all(not item.qualifies for item in result.comparisons)


def test_actual_pattern_validates_schema_and_checked_in_outputs_match():
    result = run_pattern_milestone(ROOT)
    schema = json.loads((ROOT / "schemas/recurring_pattern.schema.json").read_text())

    assert len(result.detection.patterns) == 1
    validate_project_schema(result.detection.patterns[0].to_dict(), schema)
    fixture_dir = ROOT / "fixtures/synthetic"
    for name, expected in rendered_pattern_outputs(result).items():
        assert (fixture_dir / name).read_text(encoding="utf-8") == expected
