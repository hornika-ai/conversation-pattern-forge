from __future__ import annotations

import json
import stat
from pathlib import Path

import pytest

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
