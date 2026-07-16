import json

import pytest

from conversation_pattern_forge.adapters.schema_guard import validate_project_schema
from conversation_pattern_forge.core_milestone import rendered_core_outputs, run_core_milestone


def test_frozen_slice_produces_four_bounded_episodes_and_occurrences(root_dir):
    result = run_core_milestone(root_dir)

    assert len(result.frozen_slice.records) == 5
    assert len(result.episodes) == 4
    assert len(result.occurrences) == 4
    assert {item.pseudonymous_conversation_id for item in result.episodes} == {
        "syn-conv-001",
        "syn-conv-002",
        "syn-conv-003",
        "syn-conv-005",
    }
    assert result.summary()["context_only_conversation_ids"] == ["syn-conv-004"]


def test_actual_episode_and_occurrence_outputs_validate_their_schemas(root_dir):
    result = run_core_milestone(root_dir)
    episode_schema = json.loads((root_dir / "schemas/episode.schema.json").read_text(encoding="utf-8"))
    occurrence_schema = json.loads(
        (root_dir / "schemas/comparable_occurrence.schema.json").read_text(encoding="utf-8")
    )

    for episode in result.episodes:
        validate_project_schema(episode.to_dict(), episode_schema)
    for occurrence in result.occurrences:
        validate_project_schema(occurrence.to_dict(), occurrence_schema)


def test_comparable_occurrences_are_pattern_independent(root_dir):
    result = run_core_milestone(root_dir)

    assert all("pattern_id" not in occurrence.to_dict() for occurrence in result.occurrences)
    assert all(occurrence.episode_id for occurrence in result.occurrences)
    unmapped = next(
        occurrence
        for occurrence in result.occurrences
        if occurrence.pseudonymous_conversation_id == "syn-conv-005"
    )
    assert unmapped.normalized_features["work_gesture_set"] == ["unmapped"]
    assert unmapped.normalized_features["workflow_signal"] is False


def test_core_milestone_is_reproducible_and_matches_checked_in_outputs(root_dir):
    first = run_core_milestone(root_dir)
    second = run_core_milestone(root_dir)

    assert first == second
    assert first.result_hash == "sha256:0ccfc99f8c0cb13d02c2aee0d7993ed5da9766483367e1b17956fbd59e090f55"
    fixture_dir = root_dir / "fixtures/synthetic"
    for name, expected in rendered_core_outputs(first).items():
        assert (fixture_dir / name).read_text(encoding="utf-8") == expected


def test_core_milestone_rejects_tampered_frozen_slice(root_dir, tmp_path):
    fixture_dir = tmp_path / "fixtures/synthetic"
    config_dir = tmp_path / "configs"
    fixture_dir.mkdir(parents=True)
    config_dir.mkdir()
    value = json.loads(
        (root_dir / "fixtures/synthetic/frozen_evidence_slice.json").read_text(encoding="utf-8")
    )
    value["records"][0]["fixture_version"] = "tampered"
    (fixture_dir / "frozen_evidence_slice.json").write_text(json.dumps(value), encoding="utf-8")
    (config_dir / "segmentation_rules.v1.json").write_text(
        (root_dir / "configs/segmentation_rules.v1.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="hash mismatch"):
        run_core_milestone(tmp_path)
