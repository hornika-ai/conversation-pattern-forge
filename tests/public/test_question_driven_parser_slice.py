import hashlib
import inspect
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from conversation_pattern_forge.atlas import generic_clusters, question
from conversation_pattern_forge.discovery.evidence_resolver import (
    EvidenceResolutionError,
    resolve_evidence_ref,
)
from conversation_pattern_forge.public_vertical_slice import (
    execute_public_vertical_slice,
    rendered_outputs,
)
import conversation_pattern_forge.public_vertical_slice as public_slice_module


FIXTURE_RELATIVE = Path("fixtures/synthetic/parser_shaped_public_pack")
MOTION_QUESTION = "Which conversations create motion sequences and draft animation prompts with continuity?"
RENDER_QUESTION = "Which conversations compare renderer options, configure duration settings, and select tools?"


def _run(root_dir: Path, question_text: str, pack: Path | None = None):
    return execute_public_vertical_slice(
        pack or root_dir / FIXTURE_RELATIVE,
        question_text,
        repository_root=root_dir,
    )


def _ranking(result) -> list[tuple[str, float]]:
    return [(item.pseudonymous_conversation_id, item.score) for item in result.candidates]


def test_public_slice_scans_every_conversation_and_is_byte_deterministic(root_dir: Path):
    first = _run(root_dir, MOTION_QUESTION)
    second = _run(root_dir, MOTION_QUESTION)

    assert len(first.pack.conversations) == 4
    assert len(first.candidates) == len(first.pack.conversations)
    assert first == second
    assert rendered_outputs(first) == rendered_outputs(second)
    assert first.scan_spec.spec_hash == second.scan_spec.spec_hash
    assert first.scan_run.result_hash == second.scan_run.result_hash


def test_two_questions_change_the_exact_ranking_and_keep_reasons_separate(root_dir: Path):
    motion = _run(root_dir, MOTION_QUESTION)
    rendering = _run(root_dir, RENDER_QUESTION)

    assert _ranking(motion) == [
        ("fixture-motion-draft", 19.25),
        ("fixture-render-compare", 11.0),
        ("fixture-theme-neighbor", 5.75),
        ("fixture-label-rename", 3.0),
    ]
    assert _ranking(rendering) == [
        ("fixture-render-compare", 19.75),
        ("fixture-motion-draft", 13.0),
        ("fixture-theme-neighbor", 5.75),
        ("fixture-label-rename", 3.0),
    ]
    assert motion.scan_spec.spec_hash != rendering.scan_spec.spec_hash
    assert motion.scan_run.result_hash != rendering.scan_run.result_hash
    assert any(reason.startswith("question_relevance|") for reason in motion.candidates[0].reasons)
    assert any(reason.startswith("explicit_work_gesture:") for reason in motion.candidates[0].reasons)


def test_human_intent_is_user_derived_theme_neighbor_is_not_workflow_and_unmapped_is_retained(root_dir: Path):
    result = _run(root_dir, MOTION_QUESTION)
    by_conversation = {item.pseudonymous_conversation_id: item for item in result.candidates}

    neighbor = by_conversation["fixture-theme-neighbor"]
    assert neighbor.signals.human_intent_refs == ()
    assert neighbor.signals.workflow_signal is False
    assert all("theme-assistant-01" not in ref for ref in neighbor.signals.human_intent_refs)

    unmapped = by_conversation["fixture-label-rename"]
    assert unmapped.signals.human_intent_refs
    assert unmapped.signals.unmapped_refs
    assert unmapped.signals.workflow_signal is False


def test_removing_one_message_changes_source_and_all_derived_hashes(
    root_dir: Path, tmp_path: Path
):
    original = _run(root_dir, MOTION_QUESTION)
    copied_pack = tmp_path / "pack"
    shutil.copytree(root_dir / FIXTURE_RELATIVE, copied_pack)
    messages_path = copied_pack / "message_records.jsonl"
    records = [json.loads(line) for line in messages_path.read_text(encoding="utf-8").splitlines()]
    records = [item for item in records if item["message_id"] != "motion-assistant-01"]
    messages_path.write_text(
        "".join(json.dumps(item, separators=(",", ":")) + "\n" for item in records),
        encoding="utf-8",
    )
    manifest_path = copied_pack / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["message_count"] = len(records)
    manifest["content_hashes"]["message_records.jsonl"] = (
        "sha256:" + hashlib.sha256(messages_path.read_bytes()).hexdigest()
    )
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    changed = _run(root_dir, MOTION_QUESTION, copied_pack)

    assert changed.pack.source_hash != original.pack.source_hash
    assert changed.lexical_index.index_hash != original.lexical_index.index_hash
    assert changed.scan_spec.spec_hash != original.scan_spec.spec_hash
    assert changed.scan_run.result_hash != original.scan_run.result_hash
    assert [item.candidate_hash for item in changed.candidates] != [
        item.candidate_hash for item in original.candidates
    ]


def test_every_candidate_evidence_ref_resolves_to_exactly_one_source_message(root_dir: Path):
    result = _run(root_dir, MOTION_QUESTION)
    resolved = []
    for candidate in result.candidates:
        for evidence_ref in candidate.evidence_refs:
            message = resolve_evidence_ref(result.pack, evidence_ref)
            assert message.evidence_ref == evidence_ref
            resolved.append(evidence_ref)
    assert resolved
    with pytest.raises(EvidenceResolutionError, match="matches=0"):
        resolve_evidence_ref(result.pack, "evidence://missing/message")

    duplicate_pack = SimpleNamespace(
        conversations=(result.pack.conversations[0], result.pack.conversations[0])
    )
    duplicate_ref = result.pack.conversations[0].messages[0].evidence_ref
    with pytest.raises(EvidenceResolutionError, match="matches=2"):
        resolve_evidence_ref(duplicate_pack, duplicate_ref)


def test_generic_clusters_are_deterministic_exploratory_and_cover_all_candidates(root_dir: Path):
    first = _run(root_dir, RENDER_QUESTION)
    second = _run(root_dir, RENDER_QUESTION)

    assert first.clusters == second.clusters
    assert {candidate_id for cluster in first.clusters for candidate_id in cluster.candidate_ids} == {
        item.candidate_id for item in first.candidates
    }
    assert all(cluster.pattern_claimed is False for cluster in first.clusters)
    assert all(cluster.shared_signals for cluster in first.clusters)


def test_generic_execution_path_contains_no_legacy_fixture_or_theme_constant():
    sources = "\n".join(
        (
            inspect.getsource(public_slice_module),
            inspect.getsource(generic_clusters),
            inspect.getsource(question),
        )
    )
    assert "syn-conv" not in sources
    assert "video_media" not in sources


def test_drill_down_requires_real_inspection_and_outputs_stop_before_downstream_artifacts(root_dir: Path):
    result = _run(root_dir, MOTION_QUESTION)
    assert result.drill_down_states
    for state in result.drill_down_states:
        assert state.status == "inspection_required"
        assert state.inspected_candidate_ids == ()
        assert state.selected_candidate_id is None

    output_names = set(rendered_outputs(result))
    forbidden = ("approval", "frozen", "episode", "occurrence", "pattern", "workflow", "skill", "provider")
    assert all(not any(term in name for term in forbidden) for name in output_names)


def test_private_lane_is_refused_before_adapter_or_input_access(root_dir: Path, monkeypatch):
    adapter_called = False

    def fail_if_called(*args, **kwargs):
        nonlocal adapter_called
        adapter_called = True
        raise AssertionError("adapter must not run")

    monkeypatch.setattr(public_slice_module, "adapt_public_parser_shaped_pack", fail_if_called)
    with pytest.raises(RuntimeError, match="Private Validation Lane is not ready"):
        execute_public_vertical_slice(
            Path("does-not-exist"),
            MOTION_QUESTION,
            repository_root=root_dir,
            lane="private",
        )
    assert adapter_called is False
