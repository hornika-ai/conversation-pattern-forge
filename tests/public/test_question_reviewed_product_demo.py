from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import ValidationError

from conversation_pattern_forge.adapters.parser_pack_v14 import read_parser_pack_v14
from conversation_pattern_forge import question_reviewed_product_demo as product_demo
from conversation_pattern_forge.question_reviewed_product_demo import (
    PUBLIC_SYNTHETIC_DEMO_QUESTIONS,
    PROFILE_RELATIVE_PATH,
    SNAPSHOT_RELATIVE_PATH,
    QuestionReviewedProductDemoError,
    QuestionReviewedProductDemoProfile,
    assert_materialized_workspace_unchanged,
    continue_question_reviewed_demo,
    load_public_demo_profile,
    materialize_public_demo_workspace,
    prepare_question_reviewed_demo,
    record_question_review_event,
    validate_materialized_parser_note_reference,
)
from conversation_pattern_forge.reviewed_pattern_workflow import (
    derive_reviewed_pattern_workflow,
)
from conversation_pattern_forge.ui.question_reviewed_view_model import (
    QuestionReviewedViewModelError,
    build_question_reviewed_view_model,
    initial_analysis_summary,
    initial_source_context,
)
from conversation_pattern_forge.ui import question_reviewed_view_model as view_model


QUESTION = "Find reusable prompt drafting workflows"


def _tree_bytes(path: Path) -> dict[str, bytes]:
    return {
        item.relative_to(path).as_posix(): item.read_bytes()
        for item in sorted(path.rglob("*"))
        if item.is_file()
    }


def _prepare(root_dir: Path, tmp_path: Path, name: str, question: str = QUESTION):
    return prepare_question_reviewed_demo(
        workspace_directory=tmp_path / f"{name}-pack",
        review_directory=tmp_path / f"{name}-review",
        question=question,
        repository_root=root_dir,
        top_k=2,
    )


def _review(root_dir: Path, demo, candidate_ids: tuple[str, ...]):
    sequence = 0
    for candidate_id in candidate_ids:
        for action in ("inspect", "classify", "select"):
            demo = record_question_review_event(
                demo,
                candidate_id=candidate_id,
                action=action,
                classification="relevant" if action == "classify" else None,
                human_rationale=(
                    "Synthetic reviewer confirmed reusable workflow evidence."
                    if action == "classify"
                    else None
                ),
                recorded_at=f"2026-07-20T12:{sequence:02d}:00Z",
                repository_root=root_dir,
            )
            sequence += 1
    return demo


def _continue(root_dir: Path, demo):
    return continue_question_reviewed_demo(
        demo,
        approved_for_local_analysis=True,
        approved_at="2026-07-20T13:00:00Z",
        segmentation_version="1.0.0",
        repository_root=root_dir,
    )


def test_profile_is_closed_versioned_public_and_contains_no_derived_results(root_dir: Path):
    profile = load_public_demo_profile(root_dir)
    assert profile.profile_version == "question-reviewed-product-demo-profile/1.0.0"
    assert profile.source_class == "public-fixture"
    assert profile.data_lane == "public"
    assert len(profile.transformations) == 2

    raw = json.loads((root_dir / PROFILE_RELATIVE_PATH).read_text(encoding="utf-8"))
    forbidden = {
        "candidate_id",
        "score",
        "rank",
        "pattern_id",
        "assessment_id",
        "workflow_id",
        "result_hash",
    }

    def keys(value):
        if isinstance(value, dict):
            return set(value) | set().union(*(keys(item) for item in value.values()))
        if isinstance(value, list):
            return set().union(*(keys(item) for item in value)) if value else set()
        return set()

    assert not forbidden.intersection(keys(raw))
    with pytest.raises(ValidationError):
        QuestionReviewedProductDemoProfile.model_validate({**raw, "unexpected": True})


def test_materialization_is_deterministic_reader_valid_and_snapshot_immutable(
    root_dir: Path, tmp_path: Path
):
    snapshot = root_dir / SNAPSHOT_RELATIVE_PATH
    before = _tree_bytes(snapshot)
    first = materialize_public_demo_workspace(
        output_directory=tmp_path / "first-pack", repository_root=root_dir
    )
    second = materialize_public_demo_workspace(
        output_directory=tmp_path / "second-pack", repository_root=root_dir
    )
    assert _tree_bytes(snapshot) == before
    assert first.snapshot_tree_hash == second.snapshot_tree_hash
    assert first.materialized_tree_hash == second.materialized_tree_hash
    assert _tree_bytes(first.path) == _tree_bytes(second.path)
    assert read_parser_pack_v14(first.path) == read_parser_pack_v14(second.path)

    profile = load_public_demo_profile(root_dir)
    raw = read_parser_pack_v14(first.path)
    messages = {(item.conversation_id, item.node_id): item for item in raw.messages}
    locators = {
        item.conversation_id: item.relative_note_path
        for item in raw.conversation_note_locators
    }
    for transformation in profile.transformations:
        message = messages[(transformation.conversation_id, transformation.node_id)]
        note = (first.path / transformation.relative_note_path).read_text(encoding="utf-8")
        assert message.text == transformation.replacement_message_text
        assert transformation.replacement_message_text in note
        assert transformation.expected_message_id in note
        assert locators[transformation.conversation_id] == transformation.relative_note_path


def test_materialization_failure_leaves_snapshot_and_output_untouched(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    snapshot = root_dir / SNAPSHOT_RELATIVE_PATH
    before = _tree_bytes(snapshot)
    output = tmp_path / "failed-pack"

    def fail(*args, **kwargs):
        raise QuestionReviewedProductDemoError("synthetic injected failure")

    monkeypatch.setattr(product_demo, "_validate_and_apply_profile", fail)
    with pytest.raises(QuestionReviewedProductDemoError):
        materialize_public_demo_workspace(
            output_directory=output, repository_root=root_dir
        )
    assert not output.exists()
    assert _tree_bytes(snapshot) == before
    assert not tuple(tmp_path.glob(f".{output.name}.tmp-*"))


def test_materialization_never_clobbers_an_existing_destination(
    root_dir: Path, tmp_path: Path
):
    output = tmp_path / "existing-pack"
    output.mkdir()
    sentinel = output / "sentinel.txt"
    sentinel.write_text("synthetic existing content\n", encoding="utf-8")
    with pytest.raises(QuestionReviewedProductDemoError, match="workspace_output_collision"):
        materialize_public_demo_workspace(
            output_directory=output,
            repository_root=root_dir,
        )
    assert sentinel.read_text(encoding="utf-8") == "synthetic existing content\n"
    assert tuple(output.iterdir()) == (sentinel,)


def test_question_changes_scan_spec_scores_reasons_and_ranking(
    root_dir: Path, tmp_path: Path
):
    assert len(PUBLIC_SYNTHETIC_DEMO_QUESTIONS) >= 2
    alpha = _prepare(root_dir, tmp_path, "alpha", PUBLIC_SYNTHETIC_DEMO_QUESTIONS[0])
    beta = _prepare(root_dir, tmp_path, "beta", PUBLIC_SYNTHETIC_DEMO_QUESTIONS[1])
    assert alpha.prepared.scan_spec.spec_hash != beta.prepared.scan_spec.spec_hash
    assert [item.candidate_id for item in alpha.prepared.candidates] != [
        item.candidate_id for item in beta.prepared.candidates
    ]
    assert [item.score for item in alpha.prepared.candidates] != [
        item.score for item in beta.prepared.candidates
    ]
    assert [item.reasons for item in alpha.prepared.candidates] != [
        item.reasons for item in beta.prepared.candidates
    ]


def test_question_domain_rejects_before_profile_snapshot_or_output_access(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    def forbidden(*args, **kwargs):
        raise AssertionError("rejected question touched the public fixture boundary")

    monkeypatch.setattr(product_demo, "load_public_demo_profile", forbidden)
    monkeypatch.setattr(product_demo, "read_parser_pack_v14", forbidden)
    monkeypatch.setattr(product_demo, "materialize_public_demo_workspace", forbidden)
    workspace = tmp_path / "blocked-pack"
    review = tmp_path / "blocked-review"
    with pytest.raises(
        QuestionReviewedProductDemoError,
        match="question_reviewed_product_demo:synthetic_question_required",
    ):
        prepare_question_reviewed_demo(
            workspace_directory=workspace,
            review_directory=review,
            question="Find another entirely synthetic workflow",
            repository_root=root_dir,
        )
    assert not workspace.exists()
    assert not review.exists()


def test_parser_note_reference_validation_and_state_neutrality(
    root_dir: Path, tmp_path: Path
):
    demo = _prepare(root_dir, tmp_path, "note-reference")
    ledger_before = demo.prepared.ledger
    for link in demo.prepared.note_links:
        reference = validate_materialized_parser_note_reference(
            demo.workspace.path,
            link.relative_note_path,
        )
        assert reference.relative_note_path == link.relative_note_path
        assert not Path(reference.relative_note_path).is_absolute()
    assert demo.prepared.ledger == ledger_before
    assert demo.prepared.ledger.events == ()


def test_parser_note_reference_accepts_renderer_characters_and_round_trips(
    tmp_path: Path,
):
    root = tmp_path / "pack"
    relative = "10_Conversations/2000/01/2000-01-01 - C# [draft] | branch^note.md"
    target = root / relative
    target.parent.mkdir(parents=True)
    target.write_text("# Synthetic note\n", encoding="utf-8")
    reference = validate_materialized_parser_note_reference(root, relative)
    assert reference.relative_note_path == relative


@pytest.mark.parametrize(
    "relative",
    (
        "/10_Conversations/note.md",
        "10_Conversations/../outside.md",
        "10_Conversations/./note.md",
        "10_Conversations\\note.md",
        "10_Conversations/note.txt",
    ),
)
def test_parser_note_reference_rejects_unsafe_paths(tmp_path: Path, relative: str):
    root = tmp_path / "pack"
    root.mkdir()
    with pytest.raises(QuestionReviewedProductDemoError):
        validate_materialized_parser_note_reference(root, relative)


def test_parser_note_reference_rejects_missing_directory_and_symlink_targets(
    tmp_path: Path,
):
    root = tmp_path / "pack"
    notes = root / "10_Conversations"
    notes.mkdir(parents=True)
    with pytest.raises(QuestionReviewedProductDemoError, match="target_unavailable"):
        validate_materialized_parser_note_reference(
            root, "10_Conversations/missing.md"
        )

    directory = notes / "directory.md"
    directory.mkdir()
    with pytest.raises(QuestionReviewedProductDemoError, match="target_invalid"):
        validate_materialized_parser_note_reference(
            root, "10_Conversations/directory.md"
        )

    outside = tmp_path / "outside.md"
    outside.write_text("outside\n", encoding="utf-8")
    target_link = notes / "target-link.md"
    target_link.symlink_to(outside)
    with pytest.raises(QuestionReviewedProductDemoError, match="symlink_refused"):
        validate_materialized_parser_note_reference(
            root, "10_Conversations/target-link.md"
        )

    external_directory = tmp_path / "external"
    external_directory.mkdir()
    (external_directory / "note.md").write_text("outside\n", encoding="utf-8")
    intermediate = notes / "linked"
    intermediate.symlink_to(external_directory, target_is_directory=True)
    with pytest.raises(QuestionReviewedProductDemoError, match="symlink_refused"):
        validate_materialized_parser_note_reference(
            root, "10_Conversations/linked/note.md"
        )

    root_link = tmp_path / "pack-link"
    root_link.symlink_to(root, target_is_directory=True)
    with pytest.raises(QuestionReviewedProductDemoError, match="root_unsafe"):
        validate_materialized_parser_note_reference(
            root_link, "10_Conversations/missing.md"
        )


@pytest.mark.parametrize("entry_kind", ("directory", "file", "symlink"))
def test_prepare_failure_preserves_concurrent_review_path(
    root_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    entry_kind: str,
):
    review = tmp_path / f"concurrent-{entry_kind}-review"
    link_target = tmp_path / f"concurrent-{entry_kind}-target"

    def fail_after_concurrent_publication(*, output_directory, **kwargs):
        path = Path(output_directory)
        if entry_kind == "directory":
            path.mkdir()
            (path / "sentinel.txt").write_bytes(b"concurrent directory\n")
        elif entry_kind == "file":
            path.write_bytes(b"concurrent file\n")
        else:
            link_target.mkdir()
            (link_target / "sentinel.txt").write_bytes(b"concurrent symlink target\n")
            path.symlink_to(link_target, target_is_directory=True)
        raise RuntimeError("synthetic downstream failure")

    monkeypatch.setattr(product_demo, "prepare_reviewed_core_run", fail_after_concurrent_publication)
    workspace = tmp_path / f"concurrent-{entry_kind}-pack"
    with pytest.raises(RuntimeError, match="synthetic downstream failure"):
        prepare_question_reviewed_demo(
            workspace_directory=workspace,
            review_directory=review,
            question=QUESTION,
            repository_root=root_dir,
        )
    assert workspace.is_dir()
    if entry_kind == "directory":
        assert (review / "sentinel.txt").read_bytes() == b"concurrent directory\n"
    elif entry_kind == "file":
        assert review.read_bytes() == b"concurrent file\n"
    else:
        assert review.is_symlink()
        assert (link_target / "sentinel.txt").read_bytes() == b"concurrent symlink target\n"


@pytest.mark.parametrize("mutation", ("replace", "mutate"))
def test_prepare_failure_preserves_published_workspace_changes(
    root_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mutation: str,
):
    workspace = tmp_path / f"workspace-{mutation}"

    def fail_after_workspace_change(*, input_directory, **kwargs):
        path = Path(input_directory)
        if mutation == "replace":
            path.rename(tmp_path / "original-published-workspace")
            path.mkdir()
        (path / "concurrent-sentinel.txt").write_bytes(b"preserve this content\n")
        raise RuntimeError("synthetic downstream failure")

    monkeypatch.setattr(product_demo, "prepare_reviewed_core_run", fail_after_workspace_change)
    with pytest.raises(RuntimeError, match="synthetic downstream failure"):
        prepare_question_reviewed_demo(
            workspace_directory=workspace,
            review_directory=tmp_path / f"review-{mutation}",
            question=QUESTION,
            repository_root=root_dir,
        )
    assert (workspace / "concurrent-sentinel.txt").read_bytes() == b"preserve this content\n"


def test_two_explicitly_reviewed_candidates_reach_proposal_only_workflow(
    root_dir: Path, tmp_path: Path
):
    demo = _prepare(root_dir, tmp_path, "two")
    assert demo.prepared.ledger.events == ()
    candidate_ids = tuple(item.candidate_id for item in demo.prepared.candidates)
    demo = _review(root_dir, demo, candidate_ids)
    completed = _continue(root_dir, demo)

    assert len(completed.completed_run.episodes) == 2
    assert len(completed.completed_run.occurrences) == 2
    assert len(completed.pattern_workflow.detection.patterns) == 1
    assert len(completed.pattern_workflow.assessments) == 1
    assert len(completed.pattern_workflow.workflows) == 1
    workflow = completed.pattern_workflow.workflows[0]
    assert workflow.status == "proposed"
    assert all(step.execution_mode == "proposal_only" for step in workflow.steps)
    assert len(completed.pattern_workflow.proposals[0].evidence_links) == 2
    for evidence in completed.pattern_workflow.proposals[0].evidence_links:
        reference = validate_materialized_parser_note_reference(
            completed.prepared_demo.workspace.path,
            evidence.parser_note_path,
        )
        assert reference.relative_note_path == evidence.parser_note_path
    assert_materialized_workspace_unchanged(completed.prepared_demo.workspace)


def test_product_view_model_leads_with_human_summaries_and_retains_traceability(
    root_dir: Path, tmp_path: Path
):
    demo = _prepare(root_dir, tmp_path, "product-view")
    initial = build_question_reviewed_view_model(demo.prepared)
    assert initial.summary_metrics == (
        ("Candidate conversations", 2),
        ("Possible matches", 2),
        ("Selected", 0),
    )
    assert initial.review_status_label == "Not started"
    assert initial.source_context.status == "validated"
    assert initial.source_context.conversation_count == 2
    assert initial.source_context.source_class == "public-fixture"
    assert initial.source_context.read_only is True
    assert initial.possible_match_count == 2
    assert initial.comparison_set.selected_count == 0
    assert initial.comparison_set.can_confirm is False
    assert initial.comparison_set.confirm_label is None
    assert all(item.match_label == "Possible match" for item in initial.candidates)
    assert [item.title for item in initial.candidates] == [
        "Synthetic alpha",
        "Synthetic beta",
    ]
    assert all(item.summary.startswith("This conversation") for item in initial.candidates)
    assert all(3 <= len(item.key_signals) <= 5 for item in initial.candidates)
    assert all(item.candidate_id.startswith("candidate-") for item in initial.candidates)
    assert all(item.parser_note_path.startswith("10_Conversations/") for item in initial.candidates)

    reviewed = _review(
        root_dir,
        demo,
        tuple(item.candidate_id for item in demo.prepared.candidates),
    )
    reviewed_view = build_question_reviewed_view_model(reviewed.prepared)
    assert reviewed_view.comparison_set.selected_count == 2
    assert reviewed_view.comparison_set.selected_titles == (
        "Synthetic alpha",
        "Synthetic beta",
    )
    assert reviewed_view.comparison_set.confirm_label == "Confirm comparison set"
    completed = _continue(root_dir, reviewed)
    final = build_question_reviewed_view_model(
        completed.prepared_demo.prepared,
        completed,
    )
    assert final.summary_metrics == (
        ("Evidence episodes", 2),
        ("Comparable evidence", 2),
        ("Recurring patterns", 1),
        ("Proposed workflows", 1),
    )
    assert final.patterns[0].title == "Reusable instruction-drafting workflow"
    assert final.patterns[0].shared_gestures == ("Draft instructions",)
    assert final.assessments[0].route_label == "Reusable workflow"
    assert final.workflows[0].title == "Reusable instruction-drafting workflow"
    assert final.workflows[0].approval_label == "not approved"
    assert final.workflows[0].plain_language_summary.startswith("Turn the reviewed context")
    assert final.workflows[0].suggested_sequence == (
        "Draft an instruction artifact from supplied synthetic-safe context.",
    )
    assert final.workflows[0].inputs == ("Instruction context",)
    assert final.workflows[0].outputs == ("Draft instruction artifact",)
    assert final.workflows[0].raw_inputs == ("instruction_context",)
    assert final.workflows[0].raw_outputs == ("draft_instruction_artifact",)
    assert final.workflows[0].constraints == (
        "Human review required before approval",
        "Synthetic evidence only",
        "Safe demo mode required",
        "No external writes",
        "No provider calls",
        "Human verification of context and constraints required",
    )
    assert final.workflows[0].raw_constraints == (
        "proposal_only_until_version_targeted_human_review",
        "synthetic_fixture_evidence_only",
        "safe_demo_mode_required",
        "no_external_writes",
        "no_provider_calls",
        "human_must_verify_source_context_and_constraints",
    )
    primary_workflow_text = (
        final.workflows[0].goal,
        *final.workflows[0].inputs,
        *final.workflows[0].outputs,
        *final.workflows[0].constraints,
        *(step.action for step in final.workflows[0].steps),
    )
    assert all("_" not in value for value in primary_workflow_text)
    assert [item.conversation_title for item in final.workflows[0].evidence] == [
        "Synthetic alpha",
        "Synthetic beta",
    ]
    lineage = {item.label: item for item in final.analysis_lineage}
    assert lineage["Local evidence approval"].status == "Complete"
    assert lineage["Verified reviewed-Core run"].status == "Complete"
    assert lineage["Frozen evidence slice"].status == "Complete"
    assert lineage["Recurring pattern"].status == "Complete"
    assert lineage["Pattern assessment"].status == "Complete"
    assert lineage["Conditional workflow proposal"].status == "Complete"


def test_pre_run_source_and_analysis_projections_are_declarative():
    source = initial_source_context()
    analysis = initial_analysis_summary()

    assert source.status == "not_materialized"
    assert source.conversation_count is None
    assert source.read_only is False
    assert "Prepared after you start" in source.compact_label
    assert analysis.status_label == "Waiting to start"
    assert analysis.completed_count == 0
    assert analysis.current_boundary is None


@pytest.mark.parametrize("invalid_count", (None, True, 0, -1, "2"))
def test_view_model_refuses_noncanonical_source_conversation_count(
    root_dir: Path,
    tmp_path: Path,
    invalid_count,
):
    demo = _prepare(root_dir, tmp_path, f"bad-count-{invalid_count!s}")
    counts = dict(demo.prepared.scan_run.counts)
    if invalid_count is None:
        counts.pop("conversations")
    else:
        counts["conversations"] = invalid_count
    prepared = replace(
        demo.prepared,
        scan_run=replace(demo.prepared.scan_run, counts=counts),
    )

    with pytest.raises(
        QuestionReviewedViewModelError,
        match="question_reviewed_view_model:invalid_source_conversation_count",
    ):
        build_question_reviewed_view_model(prepared)


def test_workflow_primary_projection_fails_closed_for_an_unmapped_emitted_token(
    root_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    demo = _prepare(root_dir, tmp_path, "unknown-workflow-token")
    reviewed = _review(
        root_dir,
        demo,
        tuple(item.candidate_id for item in demo.prepared.candidates),
    )
    completed = _continue(root_dir, reviewed)
    monkeypatch.delitem(view_model._WORKFLOW_DISPLAY_LABELS, "instruction_context")

    with pytest.raises(
        QuestionReviewedViewModelError,
        match="question_reviewed_view_model:unknown_workflow_display_token",
    ):
        build_question_reviewed_view_model(
            completed.prepared_demo.prepared,
            completed,
        )


def test_one_selected_candidate_is_explicit_non_result(root_dir: Path, tmp_path: Path):
    demo = _prepare(root_dir, tmp_path, "one")
    demo = _review(root_dir, demo, (demo.prepared.candidates[0].candidate_id,))
    completed = _continue(root_dir, demo)
    assert len(completed.completed_run.occurrences) == 1
    assert completed.pattern_workflow.detection.patterns == ()
    assert completed.pattern_workflow.assessments == ()
    assert completed.pattern_workflow.workflows == ()


def test_completed_core_projects_without_any_second_scan_or_core_replay(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    demo = _prepare(root_dir, tmp_path, "no-replay")
    demo = _review(
        root_dir,
        demo,
        tuple(item.candidate_id for item in demo.prepared.candidates),
    )
    completed = _continue(root_dir, demo)

    def forbidden(*args, **kwargs):
        raise AssertionError("scan or Core replay invoked")

    import conversation_pattern_forge.public_vertical_slice as scan
    import conversation_pattern_forge.public_reviewed_core_slice as core

    monkeypatch.setattr(scan, "compile_request_and_spec", forbidden)
    monkeypatch.setattr(scan, "execute_public_vertical_slice_from_pack", forbidden)
    monkeypatch.setattr(core, "read_parser_pack_v14", forbidden)
    monkeypatch.setattr(core, "extract_episodes", forbidden)
    monkeypatch.setattr(core, "normalize_episodes", forbidden)
    projected = derive_reviewed_pattern_workflow(
        completed.completed_run,
        repository_root=root_dir,
    )
    assert projected == completed.pattern_workflow


def test_same_inputs_events_and_versions_are_byte_deterministic(
    root_dir: Path, tmp_path: Path
):
    first = _prepare(root_dir, tmp_path, "repeat-first")
    second = _prepare(root_dir, tmp_path, "repeat-second")
    first = _review(
        root_dir, first, tuple(item.candidate_id for item in first.prepared.candidates)
    )
    second = _review(
        root_dir, second, tuple(item.candidate_id for item in second.prepared.candidates)
    )
    first_completed = _continue(root_dir, first)
    second_completed = _continue(root_dir, second)
    assert first_completed.pattern_workflow == second_completed.pattern_workflow
    assert _tree_bytes(first.review_directory) == _tree_bytes(second.review_directory)
    assert _tree_bytes(first.workspace.path) == _tree_bytes(second.workspace.path)


def test_safe_demo_refuses_before_profile_or_output_access(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("SAFE_DEMO_MODE", "0")
    output = tmp_path / "blocked"
    with pytest.raises(QuestionReviewedProductDemoError, match="safe_demo_mode_required"):
        materialize_public_demo_workspace(
            output_directory=output,
            repository_root=root_dir,
        )
    assert not output.exists()
