from __future__ import annotations

import hashlib
import hmac
import json
import os
import stat
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

import pytest

import conversation_pattern_forge.private_review_preview as preview_module
import conversation_pattern_forge.private_validation_boundary as boundary
import conversation_pattern_forge.public_vertical_slice as public_slice
import conversation_pattern_forge.review_preview as public_preview
from conversation_pattern_forge.adapters.parser_pack_v14 import (
    ADAPTER_VERSION,
    read_parser_pack_v14,
)
from conversation_pattern_forge.adapters.parser_pack_v14_normalizer import (
    NORMALIZER_VERSION,
    ParserPackV14Normalizer,
)
from conversation_pattern_forge.private_review_preview import (
    EXPECTED_PREVIEW_FILES,
    PREVIEW_FILENAME,
    PrivateReviewPreviewError,
    create_private_review_preview,
)
from conversation_pattern_forge.private_validation_boundary import (
    DERIVED_CANDIDATES,
    DERIVED_SUMMARY,
    PRIVATE_VALIDATION_ENV,
    PRIVATE_VALIDATION_LANE,
    RESTRICTED_MAPPING,
    RUN_MANIFEST,
    scan_private_validation,
)
from conversation_pattern_forge.serialization import canonical_json
from tests.public.parser_v14_fixture import build_extended_pack


QUESTION = "alpha motion draft prompt deliver output"
OTHER_QUESTION = "beta renderer cache response"
OPT_IN = {PRIVATE_VALIDATION_ENV: "1"}
TEST_SECRET = b"public-contract-test-secret-32b!!"
SOURCE_IDS = ("contract-conversation-alpha", "contract-conversation-beta")
SPECIAL_NOTE = "10_Conversations/2000/01/2000-01-01 - C# [draft] | branch^note.md"


def _inventory(path: Path) -> dict[str, str]:
    return {
        item.relative_to(path).as_posix(): hashlib.sha256(item.read_bytes()).hexdigest()
        for item in sorted(path.rglob("*"))
        if item.is_file()
    }


def _jsonl(path: Path) -> tuple[dict, ...]:
    return tuple(
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
    )


def _new_run(root_dir: Path, tmp_path: Path, *, name: str = "case") -> tuple[Path, Path]:
    pack = build_extended_pack(root_dir, tmp_path / f"{name}-pack")
    run = tmp_path / f"{name}-run"
    scan_private_validation(
        input_directory=pack,
        output_directory=run,
        question=QUESTION,
        top_k=10,
        lane=PRIVATE_VALIDATION_LANE,
        confirmed=True,
        environment=OPT_IN,
        run_secret=TEST_SECRET,
    )
    return pack, run


def _project(pack: Path, run: Path, output: Path, question: str = QUESTION):
    return create_private_review_preview(
        input_directory=pack,
        run_directory=run,
        output_directory=output,
        question=question,
        lane=PRIVATE_VALIDATION_LANE,
        confirmed=True,
        environment=OPT_IN,
    )


def test_source_class_mismatch_remains_a_real_distinct_scan_identity(
    root_dir: Path, tmp_path: Path
):
    pack_path = build_extended_pack(root_dir, tmp_path / "mismatch-pack")
    private_pack, private_candidates, _ = boundary._rank_external_pack(
        pack_path, QUESTION, top_k=10
    )
    raw = read_parser_pack_v14(pack_path)
    synthetic_pack = ParserPackV14Normalizer().normalize(raw, source_class="synthetic")
    public = public_slice.execute_public_vertical_slice_from_pack(
        synthetic_pack,
        QUESTION,
        repository_root=root_dir,
        adapter_version=ADAPTER_VERSION,
        normalizer_version=NORMALIZER_VERSION,
    )
    taxonomy = json.loads((root_dir / "configs/atlas_taxonomy.v1.json").read_text())
    weights = json.loads((root_dir / "configs/scan_weights.v1.json").read_text())
    _, private_spec = public_slice.compile_request_and_spec(
        QUESTION,
        private_pack,
        taxonomy=taxonomy,
        weights_config=weights,
    )

    assert public.scan_spec.query_constraints["question_terms"] == private_spec.query_constraints[
        "question_terms"
    ]
    assert public.scan_spec.query_constraints["source_class"] == "synthetic"
    assert private_spec.query_constraints["source_class"] == "private-validation"
    assert public.scan_spec.spec_hash != private_spec.spec_hash
    assert [item.candidate_id for item in public.candidates] != [
        item.candidate_id for item in private_candidates
    ]
    assert [item.corpus_conversation_id for item in public.candidates] == [
        item.corpus_conversation_id for item in private_candidates
    ]
    assert [item.score for item in public.candidates] == [
        item.score for item in private_candidates
    ]
    assert [item.reasons for item in public.candidates] == [
        item.reasons for item in private_candidates
    ]
    assert [item.evidence_refs for item in public.candidates] == [
        item.evidence_refs for item in private_candidates
    ]


def test_public_preview_projection_also_accepts_one_already_calculated_scan(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    pack_path = build_extended_pack(root_dir, tmp_path / "public-projection-pack")
    raw = read_parser_pack_v14(pack_path)
    pack = ParserPackV14Normalizer().normalize(raw, source_class="synthetic")
    scan = public_slice.execute_public_vertical_slice_from_pack(
        pack,
        QUESTION,
        repository_root=root_dir,
        adapter_version=ADAPTER_VERSION,
        normalizer_version=NORMALIZER_VERSION,
    )

    def scan_forbidden(*args, **kwargs):
        raise AssertionError("public projection attempted to execute Atlas again")

    monkeypatch.setattr(
        public_preview,
        "execute_public_vertical_slice_from_pack",
        scan_forbidden,
    )
    result = public_preview.project_public_review_preview(
        raw_pack=raw,
        scan=scan,
        input_directory=pack_path,
        display_question=QUESTION,
        top_k=10,
    )
    assert result.scan is scan
    assert result.session.ordered_candidate_ids == tuple(
        candidate.candidate_id for candidate in scan.candidates
    )


@pytest.mark.parametrize(
    ("environment", "lane", "confirmed", "pattern"),
    [
        ({}, PRIVATE_VALIDATION_LANE, True, "environment_opt_in_required"),
        (OPT_IN, "public-fixture", True, "lane_opt_in_required"),
        (OPT_IN, PRIVATE_VALIDATION_LANE, False, "confirmation_required"),
    ],
)
def test_projection_triple_gate_runs_before_any_path_access(
    tmp_path: Path, monkeypatch, environment, lane, confirmed, pattern
):
    def forbidden(*args, **kwargs):
        raise AssertionError("path access occurred before the complete gate")

    monkeypatch.setattr(preview_module, "validate_private_preview_paths", forbidden)
    with pytest.raises(boundary.PrivateValidationBoundaryError, match=pattern):
        create_private_review_preview(
            input_directory=tmp_path / "not-opened-pack",
            run_directory=tmp_path / "not-opened-run",
            output_directory=tmp_path / "not-created-output",
            question=QUESTION,
            lane=lane,
            confirmed=confirmed,
            environment=environment,
        )
    assert not (tmp_path / "not-created-output").exists()


def test_projection_reuses_exact_ranking_without_any_scan_and_is_state_neutral(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    pack, run = _new_run(root_dir, tmp_path)
    pack_before = _inventory(pack)
    run_before = _inventory(run)
    published_candidates = _jsonl(run / DERIVED_CANDIDATES)
    mapping = json.loads((run / RESTRICTED_MAPPING).read_text(encoding="utf-8"))
    summary = json.loads((run / DERIVED_SUMMARY).read_text(encoding="utf-8"))
    output = tmp_path / "preview"

    def scan_forbidden(*args, **kwargs):
        raise AssertionError("projection attempted to compile or rescan")

    monkeypatch.setattr(boundary, "compile_request_and_spec", scan_forbidden)
    monkeypatch.setattr(boundary, "derive_question_driven_candidates", scan_forbidden)
    monkeypatch.setattr(public_slice, "execute_public_vertical_slice_from_pack", scan_forbidden)
    result = _project(pack, run, output)

    assert result.candidates == published_candidates
    assert [item["candidate_id"] for item in result.candidates] == [
        item["candidate_id"] for item in published_candidates
    ]
    assert [item["score"] for item in result.candidates] == [
        item["score"] for item in published_candidates
    ]
    assert [item["reasons"] for item in result.candidates] == [
        item["reasons"] for item in published_candidates
    ]
    assert [item["evidence_refs"] for item in result.candidates] == [
        item["evidence_refs"] for item in published_candidates
    ]
    assert result.versions == summary["versions"]
    assert result.event_count == 0
    assert result.inspected_candidate_ids == ()
    assert result.selected_candidate_id is None
    assert result.human_inspection_confirmed is False
    assert result.provider_call_performed is False
    assert set(path.name for path in output.iterdir()) == EXPECTED_PREVIEW_FILES
    assert stat.S_IMODE(output.stat().st_mode) == 0o700
    assert stat.S_IMODE((output / PREVIEW_FILENAME).stat().st_mode) == 0o600
    assert _inventory(pack) == pack_before
    assert _inventory(run) == run_before

    rendered = result.markdown
    assert QUESTION in rendered
    assert summary["question_hash"] not in rendered
    assert mapping["run_secret_hex"] not in rendered
    assert str(pack) not in rendered
    assert str(run) not in rendered
    assert str(output) not in rendered
    assert "Review events: `0`" in rendered
    assert "Review ledger: `not_started`" in rendered
    assert "inspection_required" in rendered
    assert "unclassified" in rendered
    assert "undecided" in rendered
    assert all(item["candidate_id"] in rendered for item in published_candidates)
    assert all(
        evidence_ref in rendered
        for item in published_candidates
        for evidence_ref in item["evidence_refs"]
    )
    assert all(source_id not in rendered for source_id in SOURCE_IDS)
    message_records = _jsonl(pack / "90_Evidence/messages.jsonl")
    assert all(
        not record.get("text") or record["text"] not in rendered
        for record in message_records
    )
    for conversation in mapping["conversations"]:
        assert conversation["source_conversation_id"] not in rendered
        for message in conversation["messages"]:
            assert message["source_node_id"] not in rendered
            if message["source_message_id"] is not None:
                assert message["source_message_id"] not in rendered


def test_question_hmac_mismatch_fails_before_pack_access_or_publication(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    pack, run = _new_run(root_dir, tmp_path, name="question")
    output = tmp_path / "wrong-question-preview"

    def pack_access_forbidden(*args, **kwargs):
        raise AssertionError("pack was opened before question binding succeeded")

    monkeypatch.setattr(preview_module.parser_v14, "read_parser_pack_v14", pack_access_forbidden)
    with pytest.raises(PrivateReviewPreviewError, match="display_question_does_not_match_run"):
        _project(pack, run, output, OTHER_QUESTION)
    assert not output.exists()


def test_semantic_pack_or_run_artifact_change_blocks_projection_publication(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    pack, run = _new_run(root_dir, tmp_path, name="pack-mutation")
    output = tmp_path / "pack-mutation-output"
    original_reader = preview_module.parser_v14.read_parser_pack_v14
    calls = 0

    def mutate_after_first_pack_read(path: Path):
        nonlocal calls
        raw = original_reader(path)
        calls += 1
        if calls == 1:
            conversations_path = pack / "90_Evidence/conversations.jsonl"
            conversations = list(_jsonl(conversations_path))
            conversations[0]["reviewed"] = True
            conversations_path.write_text(
                "".join(canonical_json(record) + "\n" for record in conversations),
                encoding="utf-8",
            )
        return raw

    monkeypatch.setattr(
        preview_module.parser_v14,
        "read_parser_pack_v14",
        mutate_after_first_pack_read,
    )
    with pytest.raises(PrivateReviewPreviewError, match="pack_changed_during_projection"):
        _project(pack, run, output)
    assert not output.exists()
    monkeypatch.setattr(preview_module.parser_v14, "read_parser_pack_v14", original_reader)

    run_pack, mutable_run = _new_run(root_dir, tmp_path, name="run-mutation")
    run_output = tmp_path / "run-mutation-output"
    original_render = preview_module._render_verified_private_ranking

    def mutate_after_render(*args, **kwargs):
        rendered = original_render(*args, **kwargs)
        summary_path = mutable_run / DERIVED_SUMMARY
        summary_path.write_text(
            summary_path.read_text(encoding="utf-8") + " ", encoding="utf-8"
        )
        return rendered

    monkeypatch.setattr(preview_module, "_render_verified_private_ranking", mutate_after_render)
    with pytest.raises(PrivateReviewPreviewError, match="run_changed_during_projection"):
        _project(run_pack, mutable_run, run_output)
    assert not run_output.exists()


def test_same_verified_run_produces_byte_identical_previews(
    root_dir: Path, tmp_path: Path
):
    pack, run = _new_run(root_dir, tmp_path, name="deterministic")
    first = _project(pack, run, tmp_path / "first-preview")
    second = _project(pack, run, tmp_path / "second-preview")

    assert first.markdown == second.markdown
    assert first.content_hash == second.content_hash
    assert first.review_projection_id == second.review_projection_id
    assert (tmp_path / "first-preview" / PREVIEW_FILENAME).read_bytes() == (
        tmp_path / "second-preview" / PREVIEW_FILENAME
    ).read_bytes()


def test_private_projection_preserves_safe_locator_encoding_and_round_trip(
    root_dir: Path, tmp_path: Path
):
    pack = build_extended_pack(root_dir, tmp_path / "special-pack")
    old_note = pack / "10_Conversations/2000/01/2000-01-01 - Synthetic alpha.md"
    special_note = pack.joinpath(*Path(SPECIAL_NOTE).parts)
    old_note.rename(special_note)
    locator_path = pack / "40_Views/conversation_note_locators.jsonl"
    records = list(_jsonl(locator_path))
    records[0]["relative_note_path"] = SPECIAL_NOTE
    locator_path.write_text(
        "".join(canonical_json(record) + "\n" for record in records),
        encoding="utf-8",
    )
    run = tmp_path / "special-run"
    scan_private_validation(
        input_directory=pack,
        output_directory=run,
        question=QUESTION,
        lane=PRIVATE_VALIDATION_LANE,
        confirmed=True,
        environment=OPT_IN,
        run_secret=TEST_SECRET,
    )
    result = _project(pack, run, tmp_path / "special-preview")
    encoded = result.markdown.split("[Open Parser note](<", 1)[1].split(">)", 1)[0]
    assert unquote(encoded) == SPECIAL_NOTE
    assert "%5Bdraft%5D" in encoded
    assert "%7C" in encoded
    assert "%23" in encoded
    assert "%5E" in encoded


def test_locator_not_emitted_and_ambiguous_mapping_fail_closed(
    root_dir: Path, tmp_path: Path
):
    not_emitted_pack = build_extended_pack(root_dir, tmp_path / "not-emitted-pack")
    locator = not_emitted_pack / "40_Views/conversation_note_locators.jsonl"
    locator.unlink()
    manifest_path = not_emitted_pack / "90_Evidence/pack_manifest.json"
    pack_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pack_manifest["navigation"]["conversation_note_locator"] = {
        "state": "not_emitted",
        "relative_path": None,
        "record_count": 0,
    }
    manifest_path.write_text(json.dumps(pack_manifest), encoding="utf-8")
    not_emitted_run = tmp_path / "not-emitted-run"
    scan_private_validation(
        input_directory=not_emitted_pack,
        output_directory=not_emitted_run,
        question=QUESTION,
        lane=PRIVATE_VALIDATION_LANE,
        confirmed=True,
        environment=OPT_IN,
        run_secret=TEST_SECRET,
    )
    not_emitted_output = tmp_path / "not-emitted-output"
    with pytest.raises(PrivateReviewPreviewError, match="locator_not_emitted"):
        _project(not_emitted_pack, not_emitted_run, not_emitted_output)
    assert not not_emitted_output.exists()

    pack, run = _new_run(root_dir, tmp_path, name="ambiguous")
    mapping_path = run / RESTRICTED_MAPPING
    run_manifest_path = run / RUN_MANIFEST
    mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    mapping["candidates"].append(dict(mapping["candidates"][0]))
    mapping_path.write_text(json.dumps(mapping, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(mapping_path, 0o600)
    run_manifest = json.loads(run_manifest_path.read_text(encoding="utf-8"))
    run_manifest["artifact_hashes"][RESTRICTED_MAPPING] = (
        "sha256:" + hashlib.sha256(mapping_path.read_bytes()).hexdigest()
    )
    base = {key: value for key, value in run_manifest.items() if key != "integrity_tag"}
    run_manifest["integrity_tag"] = "hmac-sha256:" + hmac.new(
        bytes.fromhex(mapping["run_secret_hex"]),
        canonical_json(base).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    run_manifest_path.write_text(
        json.dumps(run_manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.chmod(run_manifest_path, 0o600)
    ambiguous_output = tmp_path / "ambiguous-output"
    with pytest.raises(PrivateReviewPreviewError, match="ranked_mapping_must_resolve_once"):
        _project(pack, run, ambiguous_output)
    assert not ambiguous_output.exists()


def test_private_preview_path_guards_and_atomic_failure_leave_no_output(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    pack, run = _new_run(root_dir, tmp_path, name="paths")
    with pytest.raises(boundary.PrivateValidationBoundaryError, match="repository_path_refused"):
        _project(pack, run, root_dir / "forbidden-preview")
    with pytest.raises(PrivateReviewPreviewError, match="relationship_refused"):
        _project(pack, run, pack / "nested-preview")
    with pytest.raises(PrivateReviewPreviewError, match="relationship_refused"):
        _project(pack, run, run / "nested-preview")
    existing_output = tmp_path / "existing-preview"
    existing_output.mkdir()
    with pytest.raises(boundary.PrivateValidationBoundaryError, match="new_directory_required"):
        _project(pack, run, existing_output)

    mocked_output = tmp_path / "mocked-output-link"
    original_is_symlink = Path.is_symlink
    with monkeypatch.context() as path_patch:
        path_patch.setattr(
            Path,
            "is_symlink",
            lambda path: path == mocked_output or original_is_symlink(path),
        )
        with pytest.raises(boundary.PrivateValidationBoundaryError, match="symlink_refused"):
            _project(pack, run, mocked_output)

    with monkeypatch.context() as run_patch:
        run_patch.setattr(
            Path,
            "is_symlink",
            lambda path: path == run or original_is_symlink(path),
        )
        with pytest.raises(boundary.PrivateValidationBoundaryError, match="symlink_refused"):
            _project(pack, run, tmp_path / "run-link-preview")

    failed_output = tmp_path / "failed-publication"

    def fail_rename(source, destination):
        raise OSError("synthetic publication failure")

    monkeypatch.setattr(preview_module.os, "rename", fail_rename)
    with pytest.raises(PrivateReviewPreviewError, match="publication_failed"):
        _project(pack, run, failed_output)
    assert not failed_output.exists()
    assert not tuple(tmp_path.glob(".failed-publication.tmp-*"))


def test_private_preview_cli_report_is_aggregate_and_console_safe(
    root_dir: Path, tmp_path: Path
):
    pack, run = _new_run(root_dir, tmp_path, name="cli")
    output = tmp_path / "cli-preview"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "conversation_pattern_forge.private_review_preview",
            "--lane",
            PRIVATE_VALIDATION_LANE,
            "--confirm-private-validation",
            "--input",
            str(pack),
            "--run-dir",
            str(run),
            "--output",
            str(output),
            "--question",
            QUESTION,
        ],
        cwd=root_dir,
        env={**os.environ, "PYTHONPATH": "src", PRIVATE_VALIDATION_ENV: "1"},
        text=True,
        capture_output=True,
        check=True,
    )
    report = json.loads(completed.stdout)
    assert report["operation"] == "project_verified_private_ranking"
    assert report["candidate_count"] == 2
    assert report["event_count"] == 0
    assert report["human_inspection_confirmed"] is False
    assert report["provider_call_performed"] is False
    assert report["output_files"] == [PREVIEW_FILENAME]
    console = completed.stdout + completed.stderr
    assert QUESTION not in console
    assert str(pack) not in console
    assert str(run) not in console
    assert str(output) not in console
    assert all(source_id not in console for source_id in SOURCE_IDS)
