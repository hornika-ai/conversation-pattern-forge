from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

import pytest

import conversation_pattern_forge.review_preview as preview_module
from conversation_pattern_forge.adapters.parser_pack_v14 import ParserPackV14Error
from conversation_pattern_forge.review.candidate_review import EffectiveCandidateState
from conversation_pattern_forge.review.note_locator import ParserNoteLocationError
from conversation_pattern_forge.review_preview import (
    PREVIEW_FILENAME,
    PublicReviewPreviewError,
    build_public_review_preview,
    create_public_review_preview,
    validate_preview_paths,
)
from tests.public.parser_v14_fixture import build_extended_pack, read_jsonl, write_jsonl


QUESTION = "alpha motion draft prompt deliver output"
SPECIAL_NOTE = "10_Conversations/2000/01/2000-01-01 - C# [draft] | branch^note.md"


def _new_pack(root_dir: Path, tmp_path: Path, name: str = "pack") -> Path:
    return build_extended_pack(root_dir, tmp_path / name)


def test_full_public_review_preview_is_closed_deterministic_and_state_neutral(
    root_dir: Path, tmp_path: Path
):
    first_pack = _new_pack(root_dir, tmp_path, "first-pack")
    second_pack = _new_pack(root_dir, tmp_path, "second-pack")
    first_output = tmp_path / "first-output"
    second_output = tmp_path / "second-output"

    first = create_public_review_preview(
        input_directory=first_pack,
        output_directory=first_output,
        question=QUESTION,
        top_k=10,
        repository_root=root_dir,
    )
    second = create_public_review_preview(
        input_directory=second_pack,
        output_directory=second_output,
        question=QUESTION,
        top_k=10,
        repository_root=root_dir,
    )

    assert {path.name for path in first_output.iterdir()} == {PREVIEW_FILENAME}
    assert (first_output / PREVIEW_FILENAME).read_bytes() == (
        second_output / PREVIEW_FILENAME
    ).read_bytes()
    assert first.markdown == second.markdown
    assert first.content_hash == second.content_hash
    assert first.scan.scan_run.input_hash == second.scan.scan_run.input_hash
    assert first.scan.scan_run.result_hash == second.scan.scan_run.result_hash
    assert tuple(item.candidate_id for item in first.candidates) == (
        first.session.ordered_candidate_ids
    )
    assert tuple(item.score for item in first.candidates) == (19.5, 10.0)
    assert first.ledger.events == ()
    assert all(
        state.state is EffectiveCandidateState.DISCOVERED and not state.inspected
        for state in first.ledger.effective_states()
    )
    assert set(first.drill_down_statuses.values()) == {"inspection_required"}
    assert all(not state.inspected_candidate_ids for state in first.scan.drill_down_states)
    assert all(state.selected_candidate_id is None for state in first.scan.drill_down_states)

    markdown = first.markdown
    assert "| Rank | Candidate | Score | Reasons | Evidence refs |" in markdown
    assert "inspection_required" in markdown
    assert "Review question: " + QUESTION in markdown
    assert "contract-conversation-alpha" not in markdown
    assert "contract-conversation-beta" not in markdown
    assert str(first_pack) not in markdown
    assert str(first_output) not in markdown
    assert hashlib.sha256(QUESTION.encode("utf-8")).hexdigest() not in markdown
    audit_serialization = json.dumps(
        {
            "session": first.session.to_dict(),
            "ledger": first.ledger.to_dict(),
            "note_links": [item.to_dict() for item in first.note_links],
        },
        sort_keys=True,
    )
    assert QUESTION not in audit_serialization
    assert hashlib.sha256(QUESTION.encode("utf-8")).hexdigest() not in audit_serialization
    for conversation in first.scan.pack.conversations:
        assert conversation.source_identity is not None
        assert conversation.source_identity.conversation_id not in markdown
        assert conversation.source_identity.conversation_id not in audit_serialization
        for message in conversation.messages:
            if message.content:
                assert message.content not in markdown


def test_top_k_is_bounded_and_uses_ranked_official_locator(
    root_dir: Path, tmp_path: Path
):
    pack = _new_pack(root_dir, tmp_path)
    result = build_public_review_preview(
        pack,
        QUESTION,
        top_k=1,
        repository_root=root_dir,
    )
    assert len(result.candidates) == 1
    assert result.candidates[0].score == 19.5
    assert result.session.ordered_candidate_ids == (result.candidates[0].candidate_id,)
    assert result.note_links[0].relative_note_path.endswith("Synthetic alpha.md")
    assert "\n| 1 | `candidate-" in result.markdown
    assert "\n| 2 | `candidate-" not in result.markdown

    for invalid in (0, 11, True):
        with pytest.raises(PublicReviewPreviewError, match="top_k_must_be_between_1_and_10"):
            build_public_review_preview(
                pack,
                QUESTION,
                top_k=invalid,
                repository_root=root_dir,
            )


def test_not_emitted_and_unsafe_locator_fail_without_publishing(
    root_dir: Path, tmp_path: Path
):
    not_emitted = _new_pack(root_dir, tmp_path, "not-emitted")
    (not_emitted / "40_Views/conversation_note_locators.jsonl").unlink()
    manifest_path = not_emitted / "90_Evidence/pack_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["navigation"]["conversation_note_locator"] = {
        "state": "not_emitted",
        "relative_path": None,
        "record_count": 0,
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    not_emitted_output = tmp_path / "not-emitted-output"
    with pytest.raises(ParserNoteLocationError, match="not_emitted"):
        create_public_review_preview(
            input_directory=not_emitted,
            output_directory=not_emitted_output,
            question=QUESTION,
            repository_root=root_dir,
        )
    assert not not_emitted_output.exists()

    missing = _new_pack(root_dir, tmp_path, "missing-locator")
    (missing / "40_Views/conversation_note_locators.jsonl").unlink()
    missing_output = tmp_path / "missing-output"
    with pytest.raises(ParserPackV14Error, match="missing_required_file"):
        create_public_review_preview(
            input_directory=missing,
            output_directory=missing_output,
            question=QUESTION,
            repository_root=root_dir,
        )
    assert not missing_output.exists()

    mismatch = _new_pack(root_dir, tmp_path, "mismatched-locator")
    mismatch_path = mismatch / "40_Views/conversation_note_locators.jsonl"
    mismatch_records = read_jsonl(mismatch_path)
    mismatch_records[0]["conversation_id"] = "synthetic-unknown-conversation"
    write_jsonl(mismatch_path, mismatch_records)
    mismatch_output = tmp_path / "mismatch-output"
    with pytest.raises(ParserPackV14Error, match="locator_conversation_mismatch"):
        create_public_review_preview(
            input_directory=mismatch,
            output_directory=mismatch_output,
            question=QUESTION,
            repository_root=root_dir,
        )
    assert not mismatch_output.exists()

    unsafe = _new_pack(root_dir, tmp_path, "unsafe-locator")
    locator_path = unsafe / "40_Views/conversation_note_locators.jsonl"
    records = read_jsonl(locator_path)
    records[0]["relative_note_path"] = "10_Conversations/../unsafe.md"
    write_jsonl(locator_path, records)
    unsafe_output = tmp_path / "unsafe-output"
    with pytest.raises(ParserPackV14Error, match="invalid_locator_path"):
        create_public_review_preview(
            input_directory=unsafe,
            output_directory=unsafe_output,
            question=QUESTION,
            repository_root=root_dir,
        )
    assert not unsafe_output.exists()


def test_special_character_locator_is_encoded_and_round_trips(
    root_dir: Path, tmp_path: Path
):
    pack = _new_pack(root_dir, tmp_path, "special-pack")
    old_note = pack / "10_Conversations/2000/01/2000-01-01 - Synthetic alpha.md"
    special_note = pack.joinpath(*Path(SPECIAL_NOTE).parts)
    old_note.rename(special_note)
    locator_path = pack / "40_Views/conversation_note_locators.jsonl"
    records = read_jsonl(locator_path)
    records[0]["relative_note_path"] = SPECIAL_NOTE
    write_jsonl(locator_path, records)

    result = build_public_review_preview(
        pack,
        QUESTION,
        repository_root=root_dir,
    )
    encoded = result.markdown.split("[Open Parser note](<", 1)[1].split(">)", 1)[0]
    assert unquote(encoded) == SPECIAL_NOTE
    assert "%5Bdraft%5D" in encoded
    assert "%7C" in encoded
    assert "%23" in encoded
    assert "%5E" in encoded
    assert result.markdown.count("[Open Parser note](<") == len(result.candidates)


def test_preview_path_guards_reject_repository_nested_collision_and_symlink_states(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    pack = _new_pack(root_dir, tmp_path)
    with pytest.raises(PublicReviewPreviewError, match="repository_path_refused"):
        validate_preview_paths(pack, root_dir / "preview-output", repository_root=root_dir)
    with pytest.raises(PublicReviewPreviewError, match="input_output_relationship_refused"):
        validate_preview_paths(pack, pack / "preview-output", repository_root=root_dir)
    existing = tmp_path / "existing-output"
    existing.mkdir()
    with pytest.raises(PublicReviewPreviewError, match="new_directory_required"):
        validate_preview_paths(pack, existing, repository_root=root_dir)
    with pytest.raises(PublicReviewPreviewError, match="absolute_path_required"):
        validate_preview_paths(pack, Path("relative-output"), repository_root=root_dir)

    original_is_symlink = Path.is_symlink
    mocked_output = tmp_path / "mocked-output-link"

    with monkeypatch.context() as output_patch:
        output_patch.setattr(
            Path,
            "is_symlink",
            lambda path: path == mocked_output or original_is_symlink(path),
        )
        with pytest.raises(PublicReviewPreviewError, match="output:symlink_refused"):
            validate_preview_paths(pack, mocked_output, repository_root=root_dir)

    with monkeypatch.context() as input_patch:
        input_patch.setattr(
            Path,
            "is_symlink",
            lambda path: path == pack or original_is_symlink(path),
        )
        with pytest.raises(PublicReviewPreviewError, match="input:symlink_refused"):
            validate_preview_paths(pack, tmp_path / "safe-output", repository_root=root_dir)


def test_render_failure_leaves_no_partial_output(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    pack = _new_pack(root_dir, tmp_path)
    output = tmp_path / "failed-output"

    def fail_render(*args, **kwargs):
        raise ValueError("synthetic render failure")

    with monkeypatch.context() as render_patch:
        render_patch.setattr(
            preview_module,
            "render_candidate_review_markdown",
            fail_render,
        )
        with pytest.raises(PublicReviewPreviewError, match="build_failed"):
            create_public_review_preview(
                input_directory=pack,
                output_directory=output,
                question=QUESTION,
                repository_root=root_dir,
            )
    assert not output.exists()
    assert not tuple(tmp_path.glob(".failed-output.tmp-*"))

    publication_output = tmp_path / "failed-publication"

    def fail_rename(source, destination):
        raise OSError("synthetic rename failure")

    with monkeypatch.context() as publication_patch:
        publication_patch.setattr(preview_module.os, "rename", fail_rename)
        with pytest.raises(PublicReviewPreviewError, match="publication_failed"):
            create_public_review_preview(
                input_directory=pack,
                output_directory=publication_output,
                question=QUESTION,
                repository_root=root_dir,
            )
    assert not publication_output.exists()
    assert not tuple(tmp_path.glob(".failed-publication.tmp-*"))


def test_safe_demo_mode_and_top_level_cli_are_fail_closed_and_console_safe(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    pack = _new_pack(root_dir, tmp_path)
    blocked_output = tmp_path / "blocked-output"
    monkeypatch.setenv("SAFE_DEMO_MODE", "0")
    with pytest.raises(PublicReviewPreviewError, match="safe_demo_mode_required"):
        create_public_review_preview(
            input_directory=pack,
            output_directory=blocked_output,
            question=QUESTION,
            repository_root=root_dir,
        )
    assert not blocked_output.exists()
    monkeypatch.setenv("SAFE_DEMO_MODE", "1")

    output = tmp_path / "cli-output"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "conversation_pattern_forge.review_preview",
            "--input",
            str(pack),
            "--output",
            str(output),
            "--question",
            QUESTION,
            "--top-k",
            "10",
        ],
        cwd=root_dir,
        env={**os.environ, "PYTHONPATH": "src", "SAFE_DEMO_MODE": "1"},
        text=True,
        capture_output=True,
        check=True,
    )
    report = json.loads(completed.stdout)
    assert report["output_files"] == [PREVIEW_FILENAME]
    assert report["candidate_count"] == 2
    assert report["human_inspection_confirmed"] is False
    assert report["provider_call_performed"] is False
    assert QUESTION not in completed.stdout
    assert str(pack) not in completed.stdout
    assert str(output) not in completed.stdout
    assert set(path.name for path in output.iterdir()) == {PREVIEW_FILENAME}
