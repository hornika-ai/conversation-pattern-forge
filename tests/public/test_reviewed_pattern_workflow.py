from __future__ import annotations

import ast
import copy
import json
import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from conversation_pattern_forge.public_reviewed_core_slice import (
    RUN_FILENAME,
    continue_reviewed_core_run,
    prepare_reviewed_core_run,
    record_review_event,
)
from conversation_pattern_forge import reviewed_pattern_workflow as bridge
from conversation_pattern_forge.serialization import canonical_hash
from conversation_pattern_forge.reviewed_pattern_workflow import (
    OBSIDIAN_NOTE_CONTRACT,
    OUTPUT_FILES,
    ObsidianNoteDescriptor,
    ReviewedPatternWorkflowError,
    load_completed_reviewed_core_run,
    run_reviewed_pattern_workflow,
)
from tests.public.parser_v14_fixture import (
    build_extended_pack,
    read_jsonl,
    write_jsonl,
)


QUESTION = "Find reusable prompt drafting workflows"
GOLDEN_ROOT = Path("fixtures/synthetic/obsidian_note_vectors")


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _jsonl(path: Path):
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _tree_bytes(path: Path) -> dict[str, bytes]:
    return {
        item.relative_to(path).as_posix(): item.read_bytes()
        for item in sorted(path.rglob("*"))
        if item.is_file()
    }


def _workflow_pack(root_dir: Path, destination: Path) -> Path:
    pack = build_extended_pack(root_dir, destination)
    path = pack / "90_Evidence/messages.jsonl"
    records = read_jsonl(path)
    for record in records:
        if record["node_id"] == "alpha-node-user":
            record["text"] = (
                "Create an alpha motion plan, draft a prompt, and deliver the output "
                "using a tool."
            )
        elif record["node_id"] == "beta-node-user":
            record["text"] = (
                "Draft a beta prompt, compare options, and select a direction using "
                "a renderer."
            )
    write_jsonl(path, records)
    return pack


def _three_conversation_workflow_pack(root_dir: Path, destination: Path) -> Path:
    pack = _workflow_pack(root_dir, destination)
    evidence = pack / "90_Evidence"
    conversations = read_jsonl(evidence / "conversations.jsonl")
    messages = read_jsonl(evidence / "messages.jsonl")
    beta_conversation = next(
        item
        for item in conversations
        if item["conversation_id"] == "contract-conversation-beta"
    )
    gamma_conversation = copy.deepcopy(beta_conversation)
    gamma_conversation.update(
        {
            "chat_url": "https://chatgpt.com/c/contract-conversation-gamma",
            "conversation_id": "contract-conversation-gamma",
            "message_count": 1,
            "title": "Synthetic gamma",
        }
    )
    conversations.append(gamma_conversation)
    beta_user = next(item for item in messages if item["node_id"] == "beta-node-user")
    gamma_user = copy.deepcopy(beta_user)
    gamma_user.update(
        {
            "child_ids": [],
            "conversation_id": "contract-conversation-gamma",
            "message_id": "gamma-message-user",
            "node_id": "gamma-node-user",
            "parent_id": None,
            "text": (
                "Draft a gamma prompt, compare options, and select a direction "
                "using a renderer."
            ),
        }
    )
    messages.append(gamma_user)
    write_jsonl(evidence / "conversations.jsonl", conversations)
    write_jsonl(evidence / "messages.jsonl", messages)

    locators_path = pack / "40_Views/conversation_note_locators.jsonl"
    locators = read_jsonl(locators_path)
    gamma_note = "10_Conversations/2000/01/2000-01-01 - Synthetic gamma.md"
    locators.append(
        {
            "conversation_id": "contract-conversation-gamma",
            "relative_note_path": gamma_note,
        }
    )
    write_jsonl(locators_path, locators)
    (pack / gamma_note).write_text("# Synthetic gamma\n", encoding="utf-8")
    manifest_path = evidence / "pack_manifest.json"
    manifest = _json(manifest_path)
    manifest["counts"] = {"emitted_conversations": 3, "parsed_conversations": 3}
    manifest["navigation"]["conversation_note_locator"]["record_count"] = 3
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return pack


def _complete_reviewed_run(root_dir: Path, tmp_path: Path, name: str) -> tuple[Path, Path]:
    pack = _workflow_pack(root_dir, tmp_path / f"{name}-pack")
    run = tmp_path / f"{name}-reviewed-core"
    prepare_reviewed_core_run(
        input_directory=pack,
        output_directory=run,
        question=QUESTION,
        top_k=2,
        repository_root=root_dir,
    )
    candidate_ids = tuple(_json(run / "review_session.json")["ordered_candidate_ids"])
    for candidate_index, candidate_id in enumerate(candidate_ids):
        for event_index, action in enumerate(("inspect", "classify", "select")):
            record_review_event(
                run_directory=run,
                candidate_id=candidate_id,
                action=action,
                classification="relevant" if action == "classify" else None,
                recorded_at=(
                    f"2026-07-20T12:{candidate_index * 3 + event_index:02d}:00Z"
                ),
                repository_root=root_dir,
            )
    continue_reviewed_core_run(
        input_directory=pack,
        run_directory=run,
        approved_for_local_analysis=True,
        approved_at="2026-07-20T13:00:00Z",
        segmentation_version="1.0.0",
        repository_root=root_dir,
    )
    return pack, run


def _complete_three_conversation_run(
    root_dir: Path, tmp_path: Path, name: str
) -> tuple[Path, Path]:
    pack = _three_conversation_workflow_pack(root_dir, tmp_path / f"{name}-pack")
    run = tmp_path / f"{name}-reviewed-core"
    prepare_reviewed_core_run(
        input_directory=pack,
        output_directory=run,
        question=QUESTION,
        top_k=3,
        repository_root=root_dir,
    )
    candidate_ids = tuple(_json(run / "review_session.json")["ordered_candidate_ids"])
    assert len(candidate_ids) == 3
    for candidate_index, candidate_id in enumerate(candidate_ids):
        for event_index, action in enumerate(("inspect", "classify", "select")):
            record_review_event(
                run_directory=run,
                candidate_id=candidate_id,
                action=action,
                classification="relevant" if action == "classify" else None,
                recorded_at=(
                    f"2026-07-20T17:{candidate_index * 3 + event_index:02d}:00Z"
                ),
                repository_root=root_dir,
            )
    continue_reviewed_core_run(
        input_directory=pack,
        run_directory=run,
        approved_for_local_analysis=True,
        approved_at="2026-07-20T18:00:00Z",
        segmentation_version="1.0.0",
        repository_root=root_dir,
    )
    return pack, run


def _derive(root_dir: Path, run: Path, output: Path):
    return run_reviewed_pattern_workflow(
        review_run=run,
        output_directory=output,
        repository_root=root_dir,
        lane="public-fixture",
    )


def test_question_reviewed_core_reaches_proposed_workflow_without_second_scan(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _, run = _complete_reviewed_run(root_dir, tmp_path, "terminal")

    def forbidden(*args, **kwargs):
        raise AssertionError("question-driven scan or reviewed-Core derivation repeated")

    monkeypatch.setattr(
        "conversation_pattern_forge.public_vertical_slice.compile_request_and_spec",
        forbidden,
    )
    monkeypatch.setattr(
        "conversation_pattern_forge.public_vertical_slice.derive_question_driven_candidates",
        forbidden,
    )
    monkeypatch.setattr(
        "conversation_pattern_forge.public_vertical_slice.execute_public_vertical_slice_from_pack",
        forbidden,
    )
    monkeypatch.setattr(
        "conversation_pattern_forge.review_preview.build_public_review_preview",
        forbidden,
    )
    monkeypatch.setattr(
        "conversation_pattern_forge.atlas.index.build_lexical_index", forbidden
    )
    monkeypatch.setattr(
        "conversation_pattern_forge.adapters.parser_pack_v14.read_parser_pack_v14",
        forbidden,
    )
    monkeypatch.setattr(
        "conversation_pattern_forge.adapters.parser_pack_v14_normalizer."
        "ParserPackV14Normalizer.normalize",
        forbidden,
    )
    monkeypatch.setattr(
        "conversation_pattern_forge.discovery.review_bridge.approve_selected_candidates",
        forbidden,
    )
    monkeypatch.setattr(
        "conversation_pattern_forge.discovery.review_bridge.freeze_approved_synthetic_candidates",
        forbidden,
    )
    monkeypatch.setattr(
        "conversation_pattern_forge.core.episodes.extract_episodes", forbidden
    )
    monkeypatch.setattr(
        "conversation_pattern_forge.core.occurrences.normalize_episodes", forbidden
    )
    for name in (
        "read_parser_pack_v14",
        "build_public_review_preview",
        "approve_selected_candidates",
        "freeze_approved_synthetic_candidates",
        "extract_episodes",
        "normalize_episodes",
    ):
        monkeypatch.setattr(
            f"conversation_pattern_forge.public_reviewed_core_slice.{name}",
            forbidden,
        )

    output = tmp_path / "terminal-output"
    report = _derive(root_dir, run, output)
    assert report == {
        "operation": "derive_reviewed_pattern_workflow",
        "status": "complete",
        "result_hash": report["result_hash"],
        "pattern_count": 1,
        "assessment_count": 1,
        "workflow_candidate_count": 1,
        "obsidian_note_descriptor_count": 3,
        "output_file_count": 7,
        "provider_call_performed": False,
        "workflow_review_status": "not_started",
        "approved_workflow_status": "not_created",
        "skill_candidate_status": "not_created",
    }
    assert tuple(item.name for item in sorted(output.iterdir())) == tuple(
        sorted(OUTPUT_FILES)
    )

    workflow = _jsonl(output / "workflow_candidates.jsonl")[0]
    proposal = _jsonl(output / "reviewed_workflow_proposals.jsonl")[0]
    lineage = _json(output / "lineage_manifest.json")
    source_manifest = _json(run / RUN_FILENAME)
    assert workflow["status"] == "proposed"
    assert workflow["steps"][0]["execution_mode"] == "proposal_only"
    assert workflow["steps"][0]["step_source"] == "configured_gesture_template"
    assert tuple(item["occurrence_id"] for item in proposal["evidence_links"]) == tuple(
        workflow["supporting_occurrence_ids"]
    )
    assert proposal["question_source"]["discovery_request"]["human_request"] == QUESTION
    spec_snapshot = proposal["question_source"]["scan_spec"]
    assert {key: value for key, value in spec_snapshot.items() if key != "spec_hash"} == _json(
        run / "scan_spec.json"
    )
    assert spec_snapshot["spec_hash"] == canonical_hash(_json(run / "scan_spec.json"))
    assert proposal["question_source"]["scan_run"] == _json(run / "scan_run.json")
    assert (
        proposal["question_source"]["reviewed_core_run_hash"]
        == source_manifest["run_hash"]
    )
    assert proposal["review_provenance"]["workflow_review_status"] == "not_started"
    assert lineage["reviewed_core_run_hash"] == source_manifest["run_hash"]
    assert lineage["provider_call_performed"] is False

    source_occurrences = {
        item["occurrence_id"]: item
        for item in _jsonl(run / "comparable_occurrences.jsonl")
    }
    source_episodes = {
        item["episode_id"]: item for item in _jsonl(run / "episodes.jsonl")
    }
    source_slices = {
        record["pseudonymous_conversation_id"]: frozen_slice
        for frozen_slice in _jsonl(run / "frozen_evidence_slices.jsonl")
        for record in frozen_slice["records"]
    }
    note_links = {
        item["candidate_id"]: item["relative_note_path"]
        for item in _jsonl(run / "candidate_note_links.jsonl")
    }
    for link in proposal["evidence_links"]:
        occurrence = source_occurrences[link["occurrence_id"]]
        episode = source_episodes[link["episode_id"]]
        frozen_slice = source_slices[link["pseudonymous_conversation_id"]]
        assert link["occurrence_input_hash"] == occurrence["input_hash"]
        assert link["episode_input_hash"] == episode["input_hash"]
        assert link["frozen_slice_id"] == frozen_slice["slice_id"]
        assert link["frozen_slice_hash"] == frozen_slice["slice_hash"]
        assert link["parser_note_path"] == note_links[link["candidate_id"]]


def test_bridge_import_surface_cannot_reach_upstream_replay_components(root_dir: Path):
    source = (root_dir / "src/conversation_pattern_forge/reviewed_pattern_workflow.py")
    tree = ast.parse(source.read_text(encoding="utf-8"))
    imported = {
        (node.module, alias.name)
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    forbidden_names = {
        "read_parser_pack_v14",
        "ParserPackV14Normalizer",
        "build_lexical_index",
        "compile_request_and_spec",
        "derive_question_driven_candidates",
        "execute_public_vertical_slice_from_pack",
        "build_public_review_preview",
        "approve_selected_candidates",
        "freeze_approved_synthetic_candidates",
        "extract_episodes",
        "normalize_episodes",
    }
    assert not {name for _, name in imported} & forbidden_names


def test_bridge_is_byte_deterministic_and_does_not_mutate_source(
    root_dir: Path, tmp_path: Path
):
    _, run_a = _complete_reviewed_run(root_dir, tmp_path, "repeat-a")
    _, run_b = _complete_reviewed_run(root_dir, tmp_path, "repeat-b")
    before_a = _tree_bytes(run_a)
    before_b = _tree_bytes(run_b)
    first = _derive(root_dir, run_a, tmp_path / "output-a")
    second = _derive(root_dir, run_b, tmp_path / "output-b")
    assert first == second
    assert _tree_bytes(tmp_path / "output-a") == _tree_bytes(tmp_path / "output-b")
    assert _tree_bytes(run_a) == before_a
    assert _tree_bytes(run_b) == before_b


@pytest.mark.parametrize(
    ("field", "replacement"),
    (
        ("reviewed_core_run_hash", "sha256:" + "1" * 64),
        ("review_session_id", "review-session-contradictory"),
        ("review_ledger_hash", "sha256:" + "2" * 64),
        ("receipt_ids", ("receipt-contradictory",)),
        ("receipt_hashes", ("sha256:" + "3" * 64,)),
        ("approval_ids", ("approval-contradictory",)),
        ("approval_hashes", ("sha256:" + "4" * 64,)),
        ("frozen_slice_ids", ("slice-contradictory",)),
        ("frozen_slice_hashes", ("sha256:" + "5" * 64,)),
        ("receipt_ids", ()),
        ("approval_ids", ()),
        ("frozen_slice_ids", ()),
        ("evidence_review_status", "not_approved"),
        ("workflow_review_status", "approved"),
    ),
)
def test_recalculated_proposal_hash_cannot_hide_review_provenance_contradiction(
    root_dir: Path,
    tmp_path: Path,
    field: str,
    replacement,
):
    _, run = _complete_reviewed_run(root_dir, tmp_path, f"provenance-{field}")
    completed = load_completed_reviewed_core_run(run, repository_root=root_dir)
    result = bridge.derive_reviewed_pattern_workflow(completed, repository_root=root_dir)
    proposal = result.proposals[0]
    contradictory_review = proposal.review_provenance.model_copy(
        update={field: replacement}
    )
    contradictory = proposal.model_copy(
        update={"review_provenance": contradictory_review}
    )
    contradictory = contradictory.model_copy(
        update={"proposal_hash": canonical_hash(contradictory.hash_payload())}
    )
    with pytest.raises(
        ReviewedPatternWorkflowError, match="proposal_review_provenance_mismatch"
    ):
        bridge._validate_proposal_against_source(contradictory, completed)


def test_lineage_manifest_and_proposal_share_exact_review_provenance(
    root_dir: Path, tmp_path: Path
):
    _, run = _complete_reviewed_run(root_dir, tmp_path, "lineage-convergence")
    output = tmp_path / "lineage-convergence-output"
    _derive(root_dir, run, output)
    proposal = _jsonl(output / "reviewed_workflow_proposals.jsonl")[0]
    review = proposal["review_provenance"]
    lineage = _json(output / "lineage_manifest.json")
    for name in (
        "reviewed_core_run_hash",
        "review_session_id",
        "review_ledger_hash",
        "receipt_ids",
        "receipt_hashes",
        "approval_ids",
        "approval_hashes",
        "frozen_slice_ids",
        "frozen_slice_hashes",
        "evidence_review_status",
        "workflow_review_status",
    ):
        assert lineage[name] == review[name]


def test_regular_artifact_substitution_during_render_blocks_and_cleans_temp(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _, run = _complete_reviewed_run(root_dir, tmp_path, "regular-substitution")
    artifact = run / "comparable_occurrences.jsonl"
    original_render = bridge.rendered_outputs

    def substitute_after_derivation(result):
        rendered = original_render(result)
        replacement = tmp_path / "byte-identical-replacement"
        replacement.write_bytes(artifact.read_bytes())
        os.replace(replacement, artifact)
        return rendered

    monkeypatch.setattr(bridge, "rendered_outputs", substitute_after_derivation)
    output = tmp_path / "regular-substitution-output"
    with pytest.raises(
        ReviewedPatternWorkflowError, match="source_snapshot_changed"
    ):
        _derive(root_dir, run, output)
    assert not output.exists()
    assert not tuple(tmp_path.glob(f".{output.name}.tmp-*"))


def test_symlink_substitution_during_render_blocks_and_cleans_temp(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _, run = _complete_reviewed_run(root_dir, tmp_path, "symlink-substitution")
    artifact = run / "comparable_occurrences.jsonl"
    target = tmp_path / "symlink-target"
    target.write_bytes(artifact.read_bytes())
    original_render = bridge.rendered_outputs

    def substitute_after_derivation(result):
        rendered = original_render(result)
        artifact.unlink()
        artifact.symlink_to(target)
        return rendered

    monkeypatch.setattr(bridge, "rendered_outputs", substitute_after_derivation)
    output = tmp_path / "symlink-substitution-output"
    with pytest.raises(
        ReviewedPatternWorkflowError, match="source_snapshot_changed"
    ):
        _derive(root_dir, run, output)
    assert artifact.is_symlink()
    assert not output.exists()
    assert not tuple(tmp_path.glob(f".{output.name}.tmp-*"))


@pytest.mark.parametrize("collision_kind", ("directory", "file", "symlink"))
def test_final_publication_collision_is_exclusive_and_never_clobbers(
    root_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    collision_kind: str,
):
    _, run = _complete_reviewed_run(root_dir, tmp_path, f"collision-{collision_kind}")
    output = tmp_path / f"collision-{collision_kind}-output"
    sentinel = tmp_path / f"collision-{collision_kind}-sentinel"

    def collide(stage: str) -> None:
        assert stage == "before_exclusive_publish"
        if collision_kind == "directory":
            output.mkdir()
        elif collision_kind == "file":
            output.write_text("synthetic collision\n", encoding="utf-8")
        else:
            sentinel.mkdir()
            output.symlink_to(sentinel, target_is_directory=True)

    monkeypatch.setattr(bridge, "_publication_checkpoint", collide)
    with pytest.raises(ReviewedPatternWorkflowError, match="output_collision"):
        _derive(root_dir, run, output)
    if collision_kind == "directory":
        assert output.is_dir() and not tuple(output.iterdir())
    elif collision_kind == "file":
        assert output.read_text(encoding="utf-8") == "synthetic collision\n"
    else:
        assert output.is_symlink() and output.readlink() == sentinel
    assert not tuple(tmp_path.glob(f".{output.name}.tmp-*"))


def test_obsidian_note_contract_matches_three_canonical_golden_vectors(
    root_dir: Path, tmp_path: Path
):
    _, run = _complete_reviewed_run(root_dir, tmp_path, "golden")
    output = tmp_path / "golden-output"
    _derive(root_dir, run, output)
    values = _jsonl(output / "obsidian_note_descriptors.jsonl")
    assert [item["note_type"] for item in values] == [
        "question",
        "recurring_pattern",
        "workflow_candidate",
    ]
    golden_files = (
        root_dir / GOLDEN_ROOT / "question.json",
        root_dir / GOLDEN_ROOT / "recurring_pattern.json",
        root_dir / GOLDEN_ROOT / "workflow_candidate.json",
    )
    assert values == [_json(path) for path in golden_files]

    for value in values:
        descriptor = ObsidianNoteDescriptor(**value)
        assert descriptor.contract_version == OBSIDIAN_NOTE_CONTRACT
        assert descriptor.source_class == "public-fixture"
        assert descriptor.data_lane == "public"
        assert descriptor.reviewed_at is None
        assert "reviewed_at" not in value
        assert not any(item is None for item in value.values())
        assert value["target_relative_path"].startswith("50_Pattern_Forge/")
    question, pattern, workflow = values
    assert len(question["supporting_occurrence_ids"]) == 2
    assert "pattern_id" not in question and "workflow_id" not in question
    assert pattern["parser_note_paths"] == workflow["parser_note_paths"]
    assert all(path.startswith("10_Conversations/") for path in pattern["parser_note_paths"])
    rendered = json.dumps(values, ensure_ascii=False)
    assert "[Open Parser note]" not in rendered
    assert "../" not in rendered


def test_descriptor_rejects_lane_drift_nulls_and_unsafe_parser_paths(
    root_dir: Path, tmp_path: Path
):
    _, run = _complete_reviewed_run(root_dir, tmp_path, "validation")
    output = tmp_path / "validation-output"
    _derive(root_dir, run, output)
    workflow = _jsonl(output / "obsidian_note_descriptors.jsonl")[-1]

    for changes in (
        {"source_class": "private-validation", "data_lane": "private_validation"},
        {"reviewed_at": None},
        {"parser_note_paths": ["/absolute/note.md"]},
        {"parser_note_paths": ["10_Conversations/../escape.md"]},
        {"target_relative_path": "../Workflows/escape.md"},
    ):
        with pytest.raises(ValidationError):
            ObsidianNoteDescriptor(**{**workflow, **changes})


def test_generated_hash_excludes_only_declared_human_review_fields(
    root_dir: Path, tmp_path: Path
):
    _, run = _complete_reviewed_run(root_dir, tmp_path, "hash-contract")
    output = tmp_path / "hash-contract-output"
    _derive(root_dir, run, output)
    workflow = _jsonl(output / "obsidian_note_descriptors.jsonl")[-1]

    reviewed = ObsidianNoteDescriptor(
        **{
            **workflow,
            "human_review_status": "in_review",
            "reviewed_at": "2026-07-20T16:00:00Z",
            "review_labels": ["synthetic-review"],
        }
    )
    assert reviewed.generated_content_hash == workflow["generated_content_hash"]

    with pytest.raises(ValidationError, match="generated content hash mismatch"):
        ObsidianNoteDescriptor(
            **{
                **workflow,
                "source_scan_run_id": "scan-run-tampered",
            }
        )


def test_no_pattern_is_an_explicit_non_result_with_one_question_descriptor(
    root_dir: Path, tmp_path: Path
):
    pack = build_extended_pack(root_dir, tmp_path / "non-result-pack")
    run = tmp_path / "non-result-run"
    prepare_reviewed_core_run(
        input_directory=pack,
        output_directory=run,
        question=QUESTION,
        top_k=2,
        repository_root=root_dir,
    )
    ids = tuple(_json(run / "review_session.json")["ordered_candidate_ids"])
    for candidate_index, candidate_id in enumerate(ids):
        for event_index, action in enumerate(("inspect", "classify", "select")):
            record_review_event(
                run_directory=run,
                candidate_id=candidate_id,
                action=action,
                classification="relevant" if action == "classify" else None,
                recorded_at=f"2026-07-20T14:{candidate_index * 3 + event_index:02d}:00Z",
                repository_root=root_dir,
            )
    continue_reviewed_core_run(
        input_directory=pack,
        run_directory=run,
        approved_for_local_analysis=True,
        approved_at="2026-07-20T15:00:00Z",
        segmentation_version="1.0.0",
        repository_root=root_dir,
    )
    output = tmp_path / "non-result-output"
    report = _derive(root_dir, run, output)
    assert report["pattern_count"] == 0
    assert report["assessment_count"] == 0
    assert report["workflow_candidate_count"] == 0
    assert _json(output / "pattern_detection_summary.json")[
        "workflow_derivation_reports"
    ] == []
    descriptors = _jsonl(output / "obsidian_note_descriptors.jsonl")
    assert len(descriptors) == 1
    assert descriptors[0]["note_type"] == "question"
    assert descriptors[0]["derived_pattern_ids"] == []
    assert descriptors[0]["derived_workflow_ids"] == []


@pytest.mark.parametrize("route", ("non_workflow", "unknown"))
def test_non_workflow_routes_serialize_explicit_ineligibility(
    root_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    route: str,
):
    _, run = _complete_reviewed_run(root_dir, tmp_path, f"route-{route}")
    completed = load_completed_reviewed_core_run(run, repository_root=root_dir)
    original = bridge.assess_pattern

    def route_assessment(*args, **kwargs):
        return original(*args, **kwargs).model_copy(update={"primary_route": route})

    monkeypatch.setattr(bridge, "assess_pattern", route_assessment)
    result = bridge.derive_reviewed_pattern_workflow(
        completed, repository_root=root_dir
    )
    assert result.workflows == ()
    summary = json.loads(bridge.rendered_outputs(result)["pattern_detection_summary.json"])
    assert len(summary["workflow_derivation_reports"]) == 1
    report = summary["workflow_derivation_reports"][0]
    assert report["candidate_id"] is None
    assert report["eligible"] is False
    assert report["eligibility_checks"]["route_is_workflow"] is False
    assert "route_is_workflow" in report["ineligible_reasons"]


def test_missing_shared_gesture_template_is_serialized_without_inventing_step(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _, run = _complete_reviewed_run(root_dir, tmp_path, "missing-template")
    completed = load_completed_reviewed_core_run(run, repository_root=root_dir)
    original = bridge._load_config

    def without_templates(root: Path, name: str):
        value = original(root, name)
        if name == "workflow_derivation_rules.v1.json":
            value = copy.deepcopy(value)
            value["gesture_templates"] = {}
        return value

    monkeypatch.setattr(bridge, "_load_config", without_templates)
    result = bridge.derive_reviewed_pattern_workflow(
        completed, repository_root=root_dir
    )
    assert result.workflows == ()
    report = result.workflow_derivations[0].report()
    assert report["candidate_id"] is None
    assert report["eligibility_checks"]["all_shared_gestures_templated"] is False
    assert "all_shared_gestures_templated" in report["ineligible_reasons"]


def test_cardinality_is_dynamic_for_three_compatible_reviewed_occurrences(
    root_dir: Path, tmp_path: Path
):
    _, run = _complete_three_conversation_run(root_dir, tmp_path, "three-supports")
    output = tmp_path / "three-supports-output"
    report = _derive(root_dir, run, output)
    assert report["pattern_count"] == 1
    assert report["workflow_candidate_count"] == 1
    pattern = _jsonl(output / "recurring_patterns.jsonl")[0]
    workflow = _jsonl(output / "workflow_candidates.jsonl")[0]
    proposal = _jsonl(output / "reviewed_workflow_proposals.jsonl")[0]
    assert len(pattern["occurrence_ids"]) == 3
    assert workflow["supporting_occurrence_ids"] == pattern["occurrence_ids"]
    assert len(proposal["evidence_links"]) == 3
    descriptors = _jsonl(output / "obsidian_note_descriptors.jsonl")
    assert [item["note_type"] for item in descriptors] == [
        "question",
        "recurring_pattern",
        "workflow_candidate",
    ]


def test_incomplete_or_tampered_reviewed_core_fails_closed_before_publication(
    root_dir: Path, tmp_path: Path
):
    pack = _workflow_pack(root_dir, tmp_path / "incomplete-pack")
    incomplete = tmp_path / "incomplete-run"
    prepare_reviewed_core_run(
        input_directory=pack,
        output_directory=incomplete,
        question=QUESTION,
        top_k=2,
        repository_root=root_dir,
    )
    with pytest.raises(ValueError, match="core_complete_run_required"):
        load_completed_reviewed_core_run(incomplete, repository_root=root_dir)

    _, run = _complete_reviewed_run(root_dir, tmp_path, "tampered")
    occurrence_path = run / "comparable_occurrences.jsonl"
    occurrence_path.write_text(
        occurrence_path.read_text(encoding="utf-8").replace(
            '"workflow_signal":true', '"workflow_signal":false', 1
        ),
        encoding="utf-8",
    )
    output = tmp_path / "tampered-output"
    with pytest.raises(ValueError, match="run_artifact_hash_mismatch"):
        _derive(root_dir, run, output)
    assert not output.exists()


def test_lane_safe_demo_and_output_path_guards_are_fail_closed(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _, run = _complete_reviewed_run(root_dir, tmp_path, "guards")
    for lane, output in (
        ("private-validation", tmp_path / "wrong-lane"),
        ("public-fixture", root_dir / "forbidden-bridge-output"),
    ):
        with pytest.raises((ReviewedPatternWorkflowError, ValueError)):
            run_reviewed_pattern_workflow(
                review_run=run,
                output_directory=output,
                repository_root=root_dir,
                lane=lane,
            )
        assert not output.exists()

    monkeypatch.setenv("SAFE_DEMO_MODE", "0")
    blocked = tmp_path / "safe-demo-disabled"
    with pytest.raises(ReviewedPatternWorkflowError, match="safe_demo_mode_required"):
        _derive(root_dir, run, blocked)
    assert not blocked.exists()
