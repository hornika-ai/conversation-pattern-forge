from __future__ import annotations

import hashlib
import hmac
import json
import os
import shutil
from pathlib import Path

import pytest

import conversation_pattern_forge.private_validation_boundary as boundary
from conversation_pattern_forge.private_review_preview import (
    PREVIEW_FILENAME,
    PrivateReviewPreviewError,
    create_private_review_preview,
)
from conversation_pattern_forge.private_validation_boundary import (
    DERIVED_CANDIDATES,
    DERIVED_SUMMARY,
    EXPECTED_RUN_FILES,
    PRIVATE_VALIDATION_ENV,
    PRIVATE_VALIDATION_LANE,
    RESTRICTED_MAPPING,
    RUN_MANIFEST,
    PrivateValidationBoundaryError,
    inspect_private_validation_candidate,
    scan_private_validation,
)
from conversation_pattern_forge.serialization import canonical_hash, canonical_json
from tests.public.parser_v14_fixture import build_extended_pack


QUESTION = "alpha motion draft prompt deliver output"
OPT_IN = {PRIVATE_VALIDATION_ENV: "1"}
TEST_SECRET = b"public-contract-test-secret-32b!!"


def _new_run(root_dir: Path, tmp_path: Path, *, name: str) -> tuple[Path, Path, tuple[str, ...]]:
    pack = build_extended_pack(root_dir, tmp_path / f"{name}-pack")
    run = tmp_path / f"{name}-run"
    result = scan_private_validation(
        input_directory=pack,
        output_directory=run,
        question=QUESTION,
        top_k=10,
        lane=PRIVATE_VALIDATION_LANE,
        confirmed=True,
        environment=OPT_IN,
        run_secret=TEST_SECRET,
    )
    return pack, run, result.candidate_ids


def _project(pack: Path, run: Path, output: Path):
    return create_private_review_preview(
        input_directory=pack,
        run_directory=run,
        output_directory=output,
        question=QUESTION,
        lane=PRIVATE_VALIDATION_LANE,
        confirmed=True,
        environment=OPT_IN,
    )


def _regular_file_inventory(path: Path) -> dict[str, str]:
    return {
        item.relative_to(path).as_posix(): hashlib.sha256(item.read_bytes()).hexdigest()
        for item in sorted(path.rglob("*"))
        if item.is_file()
    }


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _write_jsonl(path: Path, records: list[dict]) -> None:
    path.write_text("".join(canonical_json(record) + "\n" for record in records), encoding="utf-8")
    os.chmod(path, 0o600)


def _reseal_changed_artifact(run: Path, relative: str) -> None:
    manifest_path = run / RUN_MANIFEST
    mapping = json.loads((run / RESTRICTED_MAPPING).read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifact_hashes"][relative] = boundary._sha256_file(run / relative)
    base = {key: value for key, value in manifest.items() if key != "integrity_tag"}
    manifest["integrity_tag"] = "hmac-sha256:" + hmac.new(
        bytes.fromhex(mapping["run_secret_hex"]),
        canonical_json(base).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.chmod(manifest_path, 0o600)


def test_regular_ambient_files_are_aggregate_warnings_and_leave_run_unchanged(
    root_dir: Path, tmp_path: Path
):
    pack, run, candidate_ids = _new_run(root_dir, tmp_path, name="regular-ambient")
    extras = {
        run / ".DS_Store": "synthetic macOS metadata",
        run / "derived/.DS_Store": "nested synthetic macOS metadata",
        run / "state/.local-index": "synthetic hidden metadata",
        run / "secrets/local-note.txt": "synthetic undeclared regular file",
    }
    for path, content in extras.items():
        path.write_text(content, encoding="utf-8")
        os.chmod(path, 0o666)
    before = _regular_file_inventory(run)

    verification = boundary._verify_private_run(run)
    assert verification.hygiene_warnings.to_safe_dict() == {
        "ignored_regular_artifact_count": 4,
        "macos_metadata_count": 2,
        "hidden_regular_count": 1,
        "undeclared_regular_count": 1,
    }
    inspected = inspect_private_validation_candidate(
        input_directory=pack,
        run_directory=run,
        candidate_id=candidate_ids[0],
        lane=PRIVATE_VALIDATION_LANE,
        confirmed=True,
        environment=OPT_IN,
    )
    assert inspected["ignored_regular_artifact_count"] == 4
    preview = _project(pack, run, tmp_path / "regular-ambient-preview")
    report = preview.console_report()
    assert report["ignored_regular_artifact_count"] == 4
    assert report["macos_metadata_count"] == 2
    assert report["hidden_regular_count"] == 1
    assert report["undeclared_regular_count"] == 1
    rendered_report = canonical_json(report)
    assert ".DS_Store" not in rendered_report
    assert "local-note.txt" not in rendered_report
    assert all(str(path) not in rendered_report for path in extras)
    assert all(content not in rendered_report for content in extras.values())
    assert all(content not in preview.markdown for content in extras.values())
    assert _regular_file_inventory(run) == before


def test_undeclared_regular_files_are_never_opened_or_parsed(
    root_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _pack, run, _candidate_ids = _new_run(root_dir, tmp_path, name="metadata-only")
    extras = {run / ".DS_Store", run / "derived/.ambient", run / "state/ambient.txt"}
    for path in extras:
        path.write_text("must remain unopened", encoding="utf-8")

    original_open = Path.open
    original_read_text = Path.read_text

    def guarded_open(path: Path, *args, **kwargs):
        if path in extras:
            raise AssertionError("undeclared regular file was opened")
        return original_open(path, *args, **kwargs)

    def guarded_read_text(path: Path, *args, **kwargs):
        if path in extras:
            raise AssertionError("undeclared regular file was parsed")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded_open)
    monkeypatch.setattr(Path, "read_text", guarded_read_text)
    verification = boundary._verify_private_run(run)
    assert verification.hygiene_warnings.ignored_regular_artifact_count == 3


def test_tolerated_regular_files_do_not_change_preview_bytes(
    root_dir: Path, tmp_path: Path
):
    pack, run, _candidate_ids = _new_run(root_dir, tmp_path, name="deterministic-hygiene")
    clean = _project(pack, run, tmp_path / "clean-preview")
    (run / ".DS_Store").write_text("synthetic metadata", encoding="utf-8")
    (run / "derived/.ambient").write_text("synthetic hidden", encoding="utf-8")
    (run / "state/ambient.txt").write_text("synthetic regular", encoding="utf-8")
    before = _regular_file_inventory(run)
    with_ambient = _project(pack, run, tmp_path / "ambient-preview")

    assert clean.markdown == with_ambient.markdown
    assert clean.content_hash == with_ambient.content_hash
    assert clean.review_projection_id == with_ambient.review_projection_id
    assert (tmp_path / "clean-preview" / PREVIEW_FILENAME).read_bytes() == (
        tmp_path / "ambient-preview" / PREVIEW_FILENAME
    ).read_bytes()
    assert _regular_file_inventory(run) == before


@pytest.mark.parametrize("mutation", ["missing", "directory", "symlink"])
def test_required_artifact_type_and_presence_remain_strict(
    root_dir: Path, tmp_path: Path, mutation: str
):
    _pack, run, _candidate_ids = _new_run(root_dir, tmp_path, name=f"required-{mutation}")
    artifact = run / DERIVED_CANDIDATES
    artifact.unlink()
    if mutation == "directory":
        artifact.mkdir()
    elif mutation == "symlink":
        artifact.symlink_to(run / DERIVED_SUMMARY)
    pattern = "required_artifact_missing" if mutation == "missing" else "required_artifact_not_regular"
    with pytest.raises(PrivateValidationBoundaryError, match=pattern):
        boundary._verify_private_run(run)


def test_hash_and_manifest_hmac_mismatches_remain_blocking(root_dir: Path, tmp_path: Path):
    _pack, hash_run, _candidate_ids = _new_run(root_dir, tmp_path, name="hash-mismatch")
    candidate_path = hash_run / DERIVED_CANDIDATES
    candidate_path.write_text(candidate_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(PrivateValidationBoundaryError, match="artifact_hash_mismatch"):
        boundary._verify_private_run(hash_run)

    _pack, hmac_run, _candidate_ids = _new_run(root_dir, tmp_path, name="hmac-mismatch")
    manifest_path = hmac_run / RUN_MANIFEST
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["integrity_tag"] = "hmac-sha256:" + "0" * 64
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    os.chmod(manifest_path, 0o600)
    with pytest.raises(PrivateValidationBoundaryError, match="integrity_tag_mismatch"):
        boundary._verify_private_run(hmac_run)


@pytest.mark.parametrize(
    ("mutation", "pattern"),
    [
        ("identity", "drill_down_state_invalid"),
        ("order", "drill_down_state_invalid"),
        ("evidence", "evidence_mapping_must_resolve_once"),
    ],
)
def test_candidate_identity_order_and_evidence_incoherence_remain_blocking(
    root_dir: Path, tmp_path: Path, mutation: str, pattern: str
):
    pack, run, candidate_ids = _new_run(root_dir, tmp_path, name=f"candidate-{mutation}")
    path = run / DERIVED_CANDIDATES
    records = _jsonl(path)
    if mutation == "identity":
        records[0]["candidate_id"] = "pcandidate-public-incoherent"
    elif mutation == "order":
        records.reverse()
    else:
        records[0]["evidence_refs"] = ["evidence://pconv-public/pmsg-public"]
    for record in records:
        base = {key: value for key, value in record.items() if key != "candidate_hash"}
        record["candidate_hash"] = canonical_hash(base)
    _write_jsonl(path, records)
    _reseal_changed_artifact(run, DERIVED_CANDIDATES)

    if mutation == "evidence":
        with pytest.raises(PrivateValidationBoundaryError, match=pattern):
            inspect_private_validation_candidate(
                input_directory=pack,
                run_directory=run,
                candidate_id=candidate_ids[0],
                lane=PRIVATE_VALIDATION_LANE,
                confirmed=True,
                environment=OPT_IN,
            )
    else:
        with pytest.raises(PrivateReviewPreviewError, match=pattern):
            _project(pack, run, tmp_path / f"candidate-{mutation}-preview")


@pytest.mark.parametrize("entry_kind", ["extra_directory", "symlink", "dsstore_directory", "dsstore_symlink"])
def test_unsafe_ambient_entry_types_remain_fail_closed(
    root_dir: Path, tmp_path: Path, entry_kind: str
):
    _pack, run, _candidate_ids = _new_run(root_dir, tmp_path, name=f"unsafe-{entry_kind}")
    if entry_kind == "extra_directory":
        (run / "ambient-directory").mkdir()
        pattern = "unexpected_directory"
    elif entry_kind == "symlink":
        (run / "ambient-link").symlink_to(run / DERIVED_SUMMARY)
        pattern = "unexpected_symlink"
    elif entry_kind == "dsstore_directory":
        (run / ".DS_Store").mkdir()
        pattern = "unexpected_directory"
    else:
        (run / ".DS_Store").symlink_to(run / DERIVED_SUMMARY)
        pattern = "unexpected_symlink"
    with pytest.raises(PrivateValidationBoundaryError, match=pattern):
        boundary._verify_private_run(run)


def test_extra_special_file_remains_fail_closed_where_supported(root_dir: Path, tmp_path: Path):
    if not hasattr(os, "mkfifo"):
        pytest.skip("FIFO creation is unavailable on this platform")
    _pack, run, _candidate_ids = _new_run(root_dir, tmp_path, name="special-entry")
    os.mkfifo(run / "ambient-fifo", 0o600)
    with pytest.raises(PrivateValidationBoundaryError, match="unexpected_special_file"):
        boundary._verify_private_run(run)


def test_atomic_residue_pattern_is_narrow_and_fail_closed(root_dir: Path, tmp_path: Path):
    _pack, blocked_run, _candidate_ids = _new_run(root_dir, tmp_path, name="atomic-blocked")
    exact_residue = blocked_run / "derived/.conversation_candidates.jsonl.tmp-0123456789abcdef"
    exact_residue.write_text("synthetic incomplete publication", encoding="utf-8")
    with pytest.raises(PrivateValidationBoundaryError, match="incomplete_publication_artifact"):
        boundary._verify_private_run(blocked_run)

    _pack, tolerated_run, _candidate_ids = _new_run(root_dir, tmp_path, name="atomic-neighbor")
    neighbor = tolerated_run / "derived/.conversation_candidates.jsonl.tmp-not-a-token"
    neighbor.write_text("synthetic unrelated hidden file", encoding="utf-8")
    verification = boundary._verify_private_run(tolerated_run)
    assert verification.hygiene_warnings.to_safe_dict() == {
        "ignored_regular_artifact_count": 1,
        "macos_metadata_count": 0,
        "hidden_regular_count": 1,
        "undeclared_regular_count": 0,
    }


def test_missing_expected_directory_and_root_permissions_remain_blocking(
    root_dir: Path, tmp_path: Path
):
    _pack, missing_run, _candidate_ids = _new_run(root_dir, tmp_path, name="missing-directory")
    shutil.rmtree(missing_run / "state")
    with pytest.raises(PrivateValidationBoundaryError, match="required_directory_missing"):
        boundary._verify_private_run(missing_run)

    _pack, open_run, _candidate_ids = _new_run(root_dir, tmp_path, name="open-root")
    os.chmod(open_run, 0o755)
    with pytest.raises(PrivateValidationBoundaryError, match="permissions_too_open"):
        boundary._verify_private_run(open_run)
