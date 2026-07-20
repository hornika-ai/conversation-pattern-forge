from __future__ import annotations

import json
import stat
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from conversation_pattern_forge import public_reviewed_core_slice as reviewed_core
from conversation_pattern_forge.core.episodes import extract_episodes
from conversation_pattern_forge.privacy.frozen_slice import FrozenEvidenceSlice
from conversation_pattern_forge.public_reviewed_core_slice import (
    APPROVALS_FILENAME,
    CORE_FILES,
    EPISODES_FILENAME,
    LEDGER_FILENAME,
    OCCURRENCES_FILENAME,
    RECEIPTS_FILENAME,
    RUN_FILENAME,
    SLICES_FILENAME,
    PublicReviewedCoreSliceError,
    continue_reviewed_core_run,
    prepare_reviewed_core_run,
    record_review_event,
)
from tests.public.parser_v14_fixture import build_extended_pack


ALPHA_QUESTION = "alpha motion draft prompt deliver output"
BETA_QUESTION = "beta renderer compare configure duration select tool"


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


def _prepare(root_dir: Path, tmp_path: Path, name: str, question: str = ALPHA_QUESTION):
    pack = build_extended_pack(root_dir, tmp_path / f"{name}-pack")
    run = tmp_path / f"{name}-run"
    report = prepare_reviewed_core_run(
        input_directory=pack,
        output_directory=run,
        question=question,
        top_k=2,
        repository_root=root_dir,
    )
    return pack, run, report


def _candidate_ids(run: Path) -> tuple[str, ...]:
    return tuple(_json(run / "review_session.json")["ordered_candidate_ids"])


def _select(root_dir: Path, run: Path, candidate_id: str) -> None:
    for action, recorded_at, classification in (
        ("inspect", "2026-07-19T10:00:00Z", None),
        ("classify", "2026-07-19T10:01:00Z", "relevant"),
        ("select", "2026-07-19T10:02:00Z", None),
    ):
        record_review_event(
            run_directory=run,
            candidate_id=candidate_id,
            action=action,
            classification=classification,
            recorded_at=recorded_at,
            human_rationale=(
                "Synthetic evidence explicitly reviewed for local analysis."
                if action == "classify"
                else None
            ),
            repository_root=root_dir,
        )


def _continue(root_dir: Path, pack: Path, run: Path):
    return continue_reviewed_core_run(
        input_directory=pack,
        run_directory=run,
        approved_for_local_analysis=True,
        approved_at="2026-07-19T10:03:00Z",
        segmentation_version="1.0.0",
        repository_root=root_dir,
    )


def test_prepare_record_continue_derives_core_directly_with_continuous_lineage(
    root_dir: Path, tmp_path: Path
):
    pack, run, prepared = _prepare(root_dir, tmp_path, "happy")
    candidate_id = _candidate_ids(run)[0]
    ledger_before = _json(run / LEDGER_FILENAME)
    assert ledger_before["events"] == []
    assert prepared["human_actions_inferred"] is False
    assert "inspection_required" in (run / "candidate-review-preview.md").read_text(
        encoding="utf-8"
    )

    _select(root_dir, run, candidate_id)
    report = _continue(root_dir, pack, run)

    assert report["status"] == "core_complete"
    assert report["episode_count"] == 1
    assert report["occurrence_count"] == 1
    assert CORE_FILES.issubset({item.name for item in run.iterdir()})
    assert stat.S_IMODE(run.stat().st_mode) == 0o700
    assert all(
        stat.S_IMODE(item.stat().st_mode) == 0o600
        for item in run.iterdir()
        if item.is_file()
    )
    ledger = _json(run / LEDGER_FILENAME)
    receipt = _jsonl(run / RECEIPTS_FILENAME)[0]
    approval = _jsonl(run / APPROVALS_FILENAME)[0]
    frozen_value = _jsonl(run / SLICES_FILENAME)[0]
    episode = _jsonl(run / EPISODES_FILENAME)[0]
    occurrence = _jsonl(run / OCCURRENCES_FILENAME)[0]
    manifest = _json(run / RUN_FILENAME)

    assert receipt["review_ledger_hash"] == ledger["ledger_hash"]
    assert receipt["review_session_id"] == ledger["session"]["review_session_id"]
    assert receipt["corpus_approval"]["approval_hash"] == approval["approval_hash"]
    assert frozen_value["corpus_approval_id"] == approval["approval_id"]
    assert episode["episode_id"] == occurrence["episode_id"]
    assert manifest["lineage"]["frozen_slice_hashes"] == [frozen_value["slice_hash"]]
    resolvable = {
        f"evidence://{record['pseudonymous_conversation_id']}/{message['message_id']}"
        for record in frozen_value["records"]
        for message in record["messages"]
    }
    assert set(episode["message_refs"]).issubset(resolvable)

    frozen = FrozenEvidenceSlice.from_dict(frozen_value)
    assert extract_episodes(frozen, segmentation_version="1.0.0")[0].to_dict() == episode


def test_identical_inputs_events_and_timestamps_are_byte_reproducible(
    root_dir: Path, tmp_path: Path
):
    pack_a, run_a, _ = _prepare(root_dir, tmp_path, "repeat-a")
    pack_b, run_b, _ = _prepare(root_dir, tmp_path, "repeat-b")
    candidate_a = _candidate_ids(run_a)[0]
    candidate_b = _candidate_ids(run_b)[0]
    assert candidate_a == candidate_b
    _select(root_dir, run_a, candidate_a)
    _select(root_dir, run_b, candidate_b)
    first = _continue(root_dir, pack_a, run_a)
    second = _continue(root_dir, pack_b, run_b)

    assert first == second
    assert _tree_bytes(run_a) == _tree_bytes(run_b)


@pytest.mark.parametrize("collision_kind", ("directory", "file", "symlink"))
def test_prepare_final_publication_collision_is_exclusive_and_never_clobbers(
    root_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    collision_kind: str,
):
    pack = build_extended_pack(root_dir, tmp_path / f"prepare-{collision_kind}-pack")
    output = tmp_path / f"prepare-{collision_kind}-run"
    sentinel = tmp_path / f"prepare-{collision_kind}-sentinel"
    collision_bytes = b"synthetic concurrent prepare collision\n"
    collision_identity: tuple[int, int, int, int] | None = None

    def collide(stage: str) -> None:
        nonlocal collision_identity
        assert stage == "before_exclusive_prepare_publish"
        if collision_kind == "directory":
            output.mkdir()
        elif collision_kind == "file":
            output.write_bytes(collision_bytes)
        else:
            sentinel.write_bytes(collision_bytes)
            output.symlink_to(sentinel)
        status = output.lstat()
        collision_identity = (
            status.st_dev,
            status.st_ino,
            status.st_mode,
            status.st_size,
        )

    monkeypatch.setattr(reviewed_core, "_prepare_publication_checkpoint", collide)
    with pytest.raises(PublicReviewedCoreSliceError, match="output_collision"):
        prepare_reviewed_core_run(
            input_directory=pack,
            output_directory=output,
            question=ALPHA_QUESTION,
            top_k=2,
            repository_root=root_dir,
        )

    status = output.lstat()
    assert collision_identity == (
        status.st_dev,
        status.st_ino,
        status.st_mode,
        status.st_size,
    )
    if collision_kind == "directory":
        assert output.is_dir() and not tuple(output.iterdir())
    elif collision_kind == "file":
        assert output.read_bytes() == collision_bytes
    else:
        assert output.is_symlink() and output.readlink() == sentinel
        assert output.read_bytes() == collision_bytes
    assert not tuple(tmp_path.glob(f".{output.name}.tmp-*"))


def test_prepare_fails_closed_when_exclusive_rename_is_unavailable(
    root_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    pack = build_extended_pack(root_dir, tmp_path / "prepare-unavailable-pack")
    output = tmp_path / "prepare-unavailable-run"
    monkeypatch.setattr(reviewed_core.sys, "platform", "unsupported")

    with pytest.raises(
        PublicReviewedCoreSliceError, match="exclusive_publication_unavailable"
    ):
        prepare_reviewed_core_run(
            input_directory=pack,
            output_directory=output,
            question=ALPHA_QUESTION,
            top_k=2,
            repository_root=root_dir,
        )

    assert not output.exists() and not output.is_symlink()
    assert not tuple(tmp_path.glob(f".{output.name}.tmp-*"))


@pytest.mark.parametrize("actions", ((), ("inspect",), ("inspect", "classify")))
def test_continue_refuses_incomplete_review_without_publishing_core(
    root_dir: Path, tmp_path: Path, actions: tuple[str, ...]
):
    pack, run, _ = _prepare(root_dir, tmp_path, "incomplete-" + str(len(actions)))
    candidate_id = _candidate_ids(run)[0]
    for sequence, action in enumerate(actions):
        record_review_event(
            run_directory=run,
            candidate_id=candidate_id,
            action=action,
            classification="relevant" if action == "classify" else None,
            recorded_at=f"2026-07-19T11:0{sequence}:00Z",
            repository_root=root_dir,
        )
    with pytest.raises(PublicReviewedCoreSliceError, match="selected_candidate_required"):
        _continue(root_dir, pack, run)
    assert not CORE_FILES.intersection({item.name for item in run.iterdir()})


def test_continue_requires_distinct_explicit_local_approval(
    root_dir: Path, tmp_path: Path
):
    pack, run, _ = _prepare(root_dir, tmp_path, "approval")
    _select(root_dir, run, _candidate_ids(run)[0])
    with pytest.raises(PublicReviewedCoreSliceError, match="local_analysis_approval_required"):
        continue_reviewed_core_run(
            input_directory=pack,
            run_directory=run,
            approved_for_local_analysis=False,
            approved_at="2026-07-19T10:03:00Z",
            segmentation_version="1.0.0",
            repository_root=root_dir,
        )
    assert not CORE_FILES.intersection({item.name for item in run.iterdir()})


def test_question_and_selection_both_change_current_run_core_outputs(
    root_dir: Path, tmp_path: Path
):
    alpha_pack, alpha_run, _ = _prepare(root_dir, tmp_path, "question-alpha", ALPHA_QUESTION)
    beta_pack, beta_run, _ = _prepare(root_dir, tmp_path, "question-beta", BETA_QUESTION)
    alpha_order = _candidate_ids(alpha_run)
    beta_order = _candidate_ids(beta_run)
    alpha_conversations = tuple(
        item["conversation_id"] for item in _json(alpha_run / "run_summary.json")["candidate_ranking"]
    )
    beta_conversations = tuple(
        item["conversation_id"] for item in _json(beta_run / "run_summary.json")["candidate_ranking"]
    )
    assert alpha_conversations == tuple(reversed(beta_conversations))
    _select(root_dir, alpha_run, alpha_order[0])
    _select(root_dir, beta_run, beta_order[0])
    _continue(root_dir, alpha_pack, alpha_run)
    _continue(root_dir, beta_pack, beta_run)
    assert (alpha_run / "scan_spec.json").read_bytes() != (beta_run / "scan_spec.json").read_bytes()
    assert (alpha_run / SLICES_FILENAME).read_bytes() != (beta_run / SLICES_FILENAME).read_bytes()
    assert (alpha_run / EPISODES_FILENAME).read_bytes() != (beta_run / EPISODES_FILENAME).read_bytes()

    first_pack, first_run, _ = _prepare(root_dir, tmp_path, "selection-first")
    second_pack, second_run, _ = _prepare(root_dir, tmp_path, "selection-second")
    order = _candidate_ids(first_run)
    _select(root_dir, first_run, order[0])
    _select(root_dir, second_run, order[1])
    _continue(root_dir, first_pack, first_run)
    _continue(root_dir, second_pack, second_run)
    assert (first_run / SLICES_FILENAME).read_bytes() != (second_run / SLICES_FILENAME).read_bytes()
    assert (first_run / OCCURRENCES_FILENAME).read_bytes() != (second_run / OCCURRENCES_FILENAME).read_bytes()


def test_new_path_never_reads_historical_downstream_replay_fixtures(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    pack, run, _ = _prepare(root_dir, tmp_path, "no-replay")
    _select(root_dir, run, _candidate_ids(run)[0])
    forbidden = {
        "frozen_evidence_slice.json",
        "episodes.jsonl",
        "comparable_occurrences.jsonl",
        "recurring_patterns.jsonl",
        "pattern_assessments.jsonl",
    }
    original = Path.read_text

    def guarded_read_text(path: Path, *args, **kwargs):
        if "fixtures" in path.parts and "synthetic" in path.parts and path.name in forbidden:
            raise AssertionError("historical downstream fixture read")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", guarded_read_text)
    report = _continue(root_dir, pack, run)
    assert report["episode_count"] == 1


def test_lane_safe_demo_and_external_output_guards_precede_publication(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    pack = build_extended_pack(root_dir, tmp_path / "guard-pack")
    for lane, output in (
        ("private-validation", tmp_path / "wrong-lane"),
        ("public-fixture", root_dir / "forbidden-reviewed-core-output"),
    ):
        with pytest.raises(ValueError):
            prepare_reviewed_core_run(
                input_directory=pack,
                output_directory=output,
                question=ALPHA_QUESTION,
                repository_root=root_dir,
                lane=lane,
            )
        assert not output.exists()

    monkeypatch.setenv("SAFE_DEMO_MODE", "0")
    blocked = tmp_path / "safe-demo-disabled"
    with pytest.raises(PublicReviewedCoreSliceError, match="safe_demo_mode_required"):
        prepare_reviewed_core_run(
            input_directory=pack,
            output_directory=blocked,
            question=ALPHA_QUESTION,
            repository_root=root_dir,
        )
    assert not blocked.exists()


def test_record_event_uses_existing_transition_contract_and_never_approves(
    root_dir: Path, tmp_path: Path
):
    _, run, _ = _prepare(root_dir, tmp_path, "events")
    candidate_id = _candidate_ids(run)[0]
    with pytest.raises(ValueError, match="inspected before classification"):
        record_review_event(
            run_directory=run,
            candidate_id=candidate_id,
            action="classify",
            classification="relevant",
            recorded_at="2026-07-19T12:00:00Z",
            repository_root=root_dir,
        )
    assert _json(run / LEDGER_FILENAME)["events"] == []
    assert not CORE_FILES.intersection({item.name for item in run.iterdir()})


@pytest.mark.parametrize(
    "failure_stage",
    (
        "revision_directory_created",
        "revision_files_written",
        "revision_validated",
        "revision_cas_verified",
    ),
)
def test_record_event_failure_before_atomic_commit_preserves_complete_old_revision(
    root_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure_stage: str,
):
    _, run, _ = _prepare(root_dir, tmp_path, f"record-failure-{failure_stage}")
    candidate_id = _candidate_ids(run)[0]
    before = _tree_bytes(run)

    def fail(stage: str) -> None:
        if stage == failure_stage:
            raise RuntimeError("synthetic transaction interruption")

    monkeypatch.setattr(reviewed_core, "_transaction_checkpoint", fail)
    with pytest.raises(RuntimeError, match="transaction interruption"):
        record_review_event(
            run_directory=run,
            candidate_id=candidate_id,
            action="inspect",
            recorded_at="2026-07-20T20:00:00Z",
            repository_root=root_dir,
        )
    assert _tree_bytes(run) == before
    assert _json(run / LEDGER_FILENAME)["events"] == []
    assert not tuple(run.parent.glob(f".{run.name}.revision-*"))


@pytest.mark.parametrize(
    "failure_stage",
    (
        "revision_directory_created",
        "revision_files_written",
        "revision_validated",
        "revision_cas_verified",
    ),
)
def test_continue_failure_before_atomic_commit_preserves_review_revision(
    root_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure_stage: str,
):
    pack, run, _ = _prepare(root_dir, tmp_path, f"continue-failure-{failure_stage}")
    _select(root_dir, run, _candidate_ids(run)[0])
    before = _tree_bytes(run)

    def fail(stage: str) -> None:
        if stage == failure_stage:
            raise RuntimeError("synthetic transaction interruption")

    monkeypatch.setattr(reviewed_core, "_transaction_checkpoint", fail)
    with pytest.raises(RuntimeError, match="transaction interruption"):
        _continue(root_dir, pack, run)
    assert _tree_bytes(run) == before
    assert not CORE_FILES.intersection({item.name for item in run.iterdir()})
    assert not tuple(run.parent.glob(f".{run.name}.revision-*"))


def test_concurrent_review_writers_serialize_without_losing_an_event(
    root_dir: Path, tmp_path: Path
):
    _, run, _ = _prepare(root_dir, tmp_path, "concurrent-review")
    candidate_ids = _candidate_ids(run)

    def inspect(value: tuple[str, str]):
        candidate_id, recorded_at = value
        return record_review_event(
            run_directory=run,
            candidate_id=candidate_id,
            action="inspect",
            recorded_at=recorded_at,
            repository_root=root_dir,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        reports = tuple(
            executor.map(
                inspect,
                (
                    (candidate_ids[0], "2026-07-20T20:01:00Z"),
                    (candidate_ids[1], "2026-07-20T20:02:00Z"),
                ),
            )
        )
    ledger = _json(run / LEDGER_FILENAME)
    assert len(ledger["events"]) == 2
    assert {item["candidate_id"] for item in ledger["events"]} == set(candidate_ids)
    assert sorted(item["event_count"] for item in reports) == [1, 2]
    assert _json(run / RUN_FILENAME)["review_ledger_hash"] == ledger["ledger_hash"]


def test_core_complete_revision_is_immutable_under_transaction_lock(
    root_dir: Path, tmp_path: Path
):
    pack, run, _ = _prepare(root_dir, tmp_path, "immutable-complete")
    candidate_id = _candidate_ids(run)[0]
    _select(root_dir, run, candidate_id)
    _continue(root_dir, pack, run)
    before = _tree_bytes(run)

    with pytest.raises(PublicReviewedCoreSliceError, match="completed_core_run_is_immutable"):
        record_review_event(
            run_directory=run,
            candidate_id=candidate_id,
            action="reopen",
            recorded_at="2026-07-20T20:03:00Z",
            repository_root=root_dir,
        )
    with pytest.raises(PublicReviewedCoreSliceError, match="completed_core_run_is_immutable"):
        _continue(root_dir, pack, run)
    assert _tree_bytes(run) == before
