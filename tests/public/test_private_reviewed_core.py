from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path

import pytest

import conversation_pattern_forge.private_reviewed_core as reviewed
import conversation_pattern_forge.private_review_preview as private_preview
import conversation_pattern_forge.private_validation_boundary as boundary
import conversation_pattern_forge.public_vertical_slice as public_slice
from conversation_pattern_forge.privacy.frozen_slice import FrozenEvidenceSlice
from conversation_pattern_forge.private_validation_boundary import (
    PRIVATE_VALIDATION_ENV,
    PRIVATE_VALIDATION_LANE,
    scan_private_validation,
)
from tests.public.parser_v14_fixture import build_extended_pack, read_jsonl, write_jsonl


QUESTION = "alpha motion draft prompt deliver output"
OPT_IN = {PRIVATE_VALIDATION_ENV: "1"}
TEST_SECRET = b"public-reviewed-core-secret-32bytes!"
SOURCE_IDS = ("contract-conversation-alpha", "contract-conversation-beta")


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _tree_hashes(path: Path) -> dict[str, str]:
    return {
        item.relative_to(path).as_posix(): hashlib.sha256(item.read_bytes()).hexdigest()
        for item in sorted(path.rglob("*"))
        if item.is_file()
    }


def _case(root_dir: Path, tmp_path: Path, name: str):
    pack = build_extended_pack(root_dir, tmp_path / f"{name}-pack")
    messages_path = pack / "90_Evidence/messages.jsonl"
    messages = read_jsonl(messages_path)
    alpha_user = next(item for item in messages if item["node_id"] == "alpha-node-user")
    alpha_user["child_ids"].append("synthetic-non-message-mapping-reference")
    write_jsonl(messages_path, messages)
    ranking = tmp_path / f"{name}-ranking"
    scan_private_validation(
        input_directory=pack,
        output_directory=ranking,
        question=QUESTION,
        top_k=2,
        lane=PRIVATE_VALIDATION_LANE,
        confirmed=True,
        environment=OPT_IN,
        run_secret=TEST_SECRET,
    )
    review = tmp_path / f"{name}-review"
    report = reviewed.prepare_private_reviewed_core(
        ranking_run=ranking,
        output_directory=review,
        created_at="2026-07-19T12:00:00Z",
        lane=PRIVATE_VALIDATION_LANE,
        confirmed=True,
        environment=OPT_IN,
    )
    return pack, ranking, review, report


def _candidate_ids(review: Path) -> tuple[str, ...]:
    return tuple(_json(review / reviewed.SESSION_FILE)["ordered_candidate_ids"])


def _event(ranking: Path, review: Path, candidate_id: str, action: str, sequence: int):
    return reviewed.record_private_review_event(
        ranking_run=ranking,
        review_directory=review,
        candidate_id=candidate_id,
        action=action,
        classification="relevant" if action == "classify" else None,
        recorded_at=f"2026-07-19T12:0{sequence}:00Z",
        human_rationale=(
            "Synthetic evidence explicitly reviewed." if action == "classify" else None
        ),
        lane=PRIVATE_VALIDATION_LANE,
        confirmed=True,
        environment=OPT_IN,
    )


def _select(ranking: Path, review: Path, candidate_id: str) -> None:
    for sequence, action in enumerate(("inspect", "classify", "select"), start=1):
        _event(ranking, review, candidate_id, action, sequence)


def _continue(pack: Path, ranking: Path, review: Path):
    return reviewed.continue_private_reviewed_core(
        input_directory=pack,
        ranking_run=ranking,
        review_directory=review,
        approved_for_local_analysis=True,
        approved_at="2026-07-19T12:04:00Z",
        segmentation_version="1.0.0",
        lane=PRIVATE_VALIDATION_LANE,
        confirmed=True,
        environment=OPT_IN,
    )


def test_prepare_consumes_canonical_ranking_without_scan_and_infers_no_action(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    pack = build_extended_pack(root_dir, tmp_path / "no-rescan-pack")
    ranking = tmp_path / "no-rescan-ranking"
    scan = scan_private_validation(
        input_directory=pack,
        output_directory=ranking,
        question=QUESTION,
        top_k=2,
        lane=PRIVATE_VALIDATION_LANE,
        confirmed=True,
        environment=OPT_IN,
        run_secret=TEST_SECRET,
    )

    def forbidden(*_args, **_kwargs):
        raise AssertionError("ranking or question compilation called during review preparation")

    monkeypatch.setattr(boundary, "_rank_external_pack", forbidden)
    monkeypatch.setattr(public_slice, "compile_request_and_spec", forbidden)
    review = tmp_path / "no-rescan-review"
    report = reviewed.prepare_private_reviewed_core(
        ranking_run=ranking,
        output_directory=review,
        created_at="2026-07-19T12:00:00Z",
        lane=PRIVATE_VALIDATION_LANE,
        confirmed=True,
        environment=OPT_IN,
    )
    session = _json(review / reviewed.SESSION_FILE)
    ledger = _json(review / reviewed.LEDGER_FILE)
    candidates = _jsonl(ranking / boundary.DERIVED_CANDIDATES)
    assert session["ordered_candidate_ids"] == list(scan.candidate_ids)
    assert session["ordered_candidate_ids"] == [item["candidate_id"] for item in candidates]
    assert ledger["events"] == []
    assert report["human_actions_inferred"] is False
    assert not (review / "derived").exists()


@pytest.mark.parametrize(
    ("environment", "lane", "confirmed"),
    (({}, PRIVATE_VALIDATION_LANE, True), (OPT_IN, "public-fixture", True), (OPT_IN, PRIVATE_VALIDATION_LANE, False)),
)
def test_triple_gate_precedes_path_access_and_publication(
    tmp_path: Path, environment: dict[str, str], lane: str, confirmed: bool
):
    output = tmp_path / "must-not-exist"
    with pytest.raises(boundary.PrivateValidationBoundaryError):
        reviewed.prepare_private_reviewed_core(
            ranking_run=tmp_path / "missing-ranking",
            output_directory=output,
            created_at="2026-07-19T12:00:00Z",
            lane=lane,
            confirmed=confirmed,
            environment=environment,
        )
    assert not output.exists()


def test_safe_demo_mode_blocks_before_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("SAFE_DEMO_MODE", "0")
    output = tmp_path / "must-not-exist"
    with pytest.raises(reviewed.PrivateReviewedCoreError, match="safe_demo_mode_required"):
        reviewed.prepare_private_reviewed_core(
            ranking_run=tmp_path / "missing-ranking",
            output_directory=output,
            created_at="2026-07-19T12:00:00Z",
            lane=PRIVATE_VALIDATION_LANE,
            confirmed=True,
            environment=OPT_IN,
        )
    assert not output.exists()


def test_review_transitions_are_explicit_append_only_and_reopenable(
    root_dir: Path, tmp_path: Path
):
    _pack, ranking, review, _ = _case(root_dir, tmp_path, "events")
    candidate = _candidate_ids(review)[0]
    with pytest.raises(reviewed.PrivateReviewedCoreError, match="review_transition_invalid"):
        _event(ranking, review, candidate, "classify", 1)
    assert _json(review / reviewed.LEDGER_FILE)["events"] == []
    _select(ranking, review, candidate)
    selected_ledger = _json(review / reviewed.LEDGER_FILE)
    _event(ranking, review, candidate, "reopen", 4)
    reopened = _json(review / reviewed.LEDGER_FILE)
    assert reopened["events"][:3] == selected_ledger["events"]
    assert reopened["ledger_hash"] != selected_ledger["ledger_hash"]
    assert len(reopened["events"]) == 4


@pytest.mark.parametrize("actions", ((), ("inspect",), ("inspect", "classify")))
def test_continue_refuses_incomplete_review_and_missing_local_approval(
    root_dir: Path, tmp_path: Path, actions: tuple[str, ...]
):
    pack, ranking, review, _ = _case(root_dir, tmp_path, "incomplete-" + str(len(actions)))
    candidate = _candidate_ids(review)[0]
    for sequence, action in enumerate(actions, start=1):
        _event(ranking, review, candidate, action, sequence)
    with pytest.raises(reviewed.PrivateReviewedCoreError):
        _continue(pack, ranking, review)
    assert not (review / "derived").exists()

    if actions == ():
        _select(ranking, review, candidate)
        with pytest.raises(reviewed.PrivateReviewedCoreError, match="local_analysis_approval"):
            reviewed.continue_private_reviewed_core(
                input_directory=pack,
                ranking_run=ranking,
                review_directory=review,
                approved_for_local_analysis=False,
                approved_at="2026-07-19T12:04:00Z",
                segmentation_version="1.0.0",
                lane=PRIVATE_VALIDATION_LANE,
                confirmed=True,
                environment=OPT_IN,
            )


def test_selected_messages_only_flow_directly_to_episode_and_occurrence(
    root_dir: Path, tmp_path: Path
):
    pack, ranking, review, _ = _case(root_dir, tmp_path, "happy")
    candidate = _candidate_ids(review)[0]
    ranking_before = _tree_hashes(ranking)
    pack_before = _tree_hashes(pack)
    _select(ranking, review, candidate)
    report = _continue(pack, ranking, review)
    assert report["status"] == "core_complete"
    assert report["selected_candidate_count"] == 1
    approval = _json(review / reviewed.APPROVAL_FILE)
    receipt = _json(review / reviewed.RECEIPT_FILE)
    frozen_value = _json(review / reviewed.SLICE_FILE)
    episodes = _jsonl(review / reviewed.EPISODES_FILE)
    occurrences = _jsonl(review / reviewed.OCCURRENCES_FILE)
    manifest = _json(review / reviewed.MANIFEST_FILE)
    assert approval["approved_candidate_ids"] == [candidate]
    assert "candidate_cluster_id" not in approval
    assert approval["permissions"] == {
        "approved_for_local_analysis": True,
        "approved_for_model_processing": False,
        "approved_for_public_demo": False,
        "approved_for_repository": False,
    }
    assert receipt["review_ledger_hash"] == _json(review / reviewed.LEDGER_FILE)["ledger_hash"]
    assert receipt["approval"]["approval_hash"] == approval["approval_hash"]
    assert len(frozen_value["records"]) == 1
    record = frozen_value["records"][0]
    assert record["candidate_id"] == candidate
    assert record["pseudonymous_conversation_id"].startswith("pconv-")
    assert all(item["message_id"].startswith("pmsg-") for item in record["messages"])
    assert any(
        str(ref).startswith("pnode-")
        for item in record["messages"]
        for ref in (item.get("parent_id"), *item.get("child_ids", []))
        if ref is not None
    )
    resolvable = {
        f"evidence://{record['pseudonymous_conversation_id']}/{item['message_id']}"
        for item in record["messages"]
    }
    assert set(record["evidence_refs"]).issubset(resolvable)
    assert "Compare beta renderer options" not in json.dumps(frozen_value)
    assert episodes and occurrences
    assert {item["episode_id"] for item in episodes} == {
        item["episode_id"] for item in occurrences
    }
    frozen = FrozenEvidenceSlice.from_dict(frozen_value)
    assert frozen.verify_hash()
    assert manifest["lineage"]["frozen_slice_hash"] == frozen.slice_hash
    assert _tree_hashes(ranking) == ranking_before
    assert _tree_hashes(pack) == pack_before
    assert stat.S_IMODE(review.stat().st_mode) == 0o700
    assert stat.S_IMODE((review / "state").stat().st_mode) == 0o700
    assert stat.S_IMODE((review / "derived").stat().st_mode) == 0o700
    assert all(
        stat.S_IMODE(item.stat().st_mode) == 0o600
        for item in review.rglob("*")
        if item.is_file()
    )


def test_source_identity_mapping_and_secret_never_leave_restricted_ranking_file(
    root_dir: Path, tmp_path: Path
):
    pack, ranking, review, _ = _case(root_dir, tmp_path, "privacy")
    _select(ranking, review, _candidate_ids(review)[0])
    report = _continue(pack, ranking, review)
    rendered = "\n".join(
        item.read_text(encoding="utf-8")
        for item in review.rglob("*")
        if item.is_file()
    )
    mapping = _json(ranking / boundary.RESTRICTED_MAPPING)
    forbidden = {mapping["run_secret_hex"], *SOURCE_IDS, str(pack), str(ranking), str(review)}
    assert all(value not in rendered for value in forbidden)
    assert "source_conversation_id" not in rendered
    assert "source_message_id" not in rendered
    assert "source_node_id" not in rendered
    assert "run_secret_hex" not in rendered
    assert all(value not in json.dumps(report) for value in forbidden)
    assert not any(
        token in item.name.lower()
        for item in review.rglob("*")
        for token in ("recurring_pattern", "workflow", "skill", "assessment")
    )


def test_same_inputs_and_timestamps_are_byte_identical_and_selection_changes_core(
    root_dir: Path, tmp_path: Path
):
    pack_a, ranking_a, review_a, _ = _case(root_dir, tmp_path, "repeat-a")
    pack_b, ranking_b, review_b, _ = _case(root_dir, tmp_path, "repeat-b")
    order = _candidate_ids(review_a)
    assert order == _candidate_ids(review_b)
    _select(ranking_a, review_a, order[0])
    _select(ranking_b, review_b, order[0])
    assert _continue(pack_a, ranking_a, review_a) == _continue(pack_b, ranking_b, review_b)
    assert _tree_hashes(review_a) == _tree_hashes(review_b)

    pack_c, ranking_c, review_c, _ = _case(root_dir, tmp_path, "different-selection")
    _select(ranking_c, review_c, order[1])
    _continue(pack_c, ranking_c, review_c)
    assert (review_a / reviewed.SLICE_FILE).read_bytes() != (review_c / reviewed.SLICE_FILE).read_bytes()
    assert (review_a / reviewed.OCCURRENCES_FILE).read_bytes() != (
        review_c / reviewed.OCCURRENCES_FILE
    ).read_bytes()


def test_tampered_ranking_or_review_fails_closed_without_core_publication(
    root_dir: Path, tmp_path: Path
):
    pack, ranking, review, _ = _case(root_dir, tmp_path, "tamper")
    _select(ranking, review, _candidate_ids(review)[0])
    ledger = review / reviewed.LEDGER_FILE
    ledger.write_text(ledger.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(reviewed.PrivateReviewedCoreError, match="artifact_hash_mismatch"):
        _continue(pack, ranking, review)
    assert not (review / "derived").exists()


def test_completed_review_is_immutable_and_contains_no_downstream_artifact(
    root_dir: Path, tmp_path: Path
):
    pack, ranking, review, _ = _case(root_dir, tmp_path, "stop")
    candidate = _candidate_ids(review)[0]
    _select(ranking, review, candidate)
    _continue(pack, ranking, review)
    with pytest.raises(reviewed.PrivateReviewedCoreError, match="completed_review_is_immutable"):
        _event(ranking, review, candidate, "reopen", 4)
    names = {item.name.lower() for item in review.rglob("*")}
    assert not any(token in name for name in names for token in ("pattern", "workflow", "skill", "assessment"))


def test_no_ranker_is_callable_during_continue(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    pack, ranking, review, _ = _case(root_dir, tmp_path, "continue-no-scan")
    _select(ranking, review, _candidate_ids(review)[0])

    def forbidden(*_args, **_kwargs):
        raise AssertionError("scanner called during reviewed-Core continuation")

    monkeypatch.setattr(boundary, "_rank_external_pack", forbidden)
    monkeypatch.setattr(public_slice, "compile_request_and_spec", forbidden)
    monkeypatch.setattr(private_preview, "create_private_review_preview", forbidden)
    assert _continue(pack, ranking, review)["status"] == "core_complete"
