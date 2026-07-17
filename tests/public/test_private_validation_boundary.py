import hashlib
import hmac
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

import conversation_pattern_forge.adapters.parser_pack_v14 as reader_module
import conversation_pattern_forge.private_validation_boundary as boundary
import conversation_pattern_forge.privacy.run_pseudonymization as pseudonym_module
from conversation_pattern_forge.private_validation_boundary import (
    DERIVED_CANDIDATES,
    DERIVED_DRILL_DOWN,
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
from conversation_pattern_forge.privacy.run_pseudonymization import PrivateRunPseudonymizer
from conversation_pattern_forge.serialization import canonical_json
from tests.public.parser_v14_fixture import SNAPSHOT_RELATIVE


ALPHA_QUESTION = "Find the synthetic alpha request"
BETA_QUESTION = "Find the synthetic beta request"
OPT_IN = {PRIVATE_VALIDATION_ENV: "1"}
TEST_SECRET = b"public-contract-test-secret-32b!!"
SECOND_SECRET = b"another-public-test-secret-32b!!"
SOURCE_IDENTITIES = (
    "contract-conversation-alpha",
    "contract-conversation-beta",
    "alpha-message-user",
    "beta-message-user",
    "alpha-node-user",
    "beta-node-user",
)


def _copy_public_pack(root_dir: Path, destination: Path) -> Path:
    shutil.copytree(root_dir / SNAPSHOT_RELATIVE, destination)
    return destination


def _inventory(path: Path) -> dict[str, str]:
    return {
        item.relative_to(path).as_posix(): hashlib.sha256(item.read_bytes()).hexdigest()
        for item in sorted(path.rglob("*"))
        if item.is_file()
    }


def _scan(
    pack: Path,
    output: Path,
    question: str = ALPHA_QUESTION,
    *,
    secret: bytes = TEST_SECRET,
    top_k: int = 10,
):
    return scan_private_validation(
        input_directory=pack,
        output_directory=output,
        question=question,
        top_k=top_k,
        lane=PRIVATE_VALIDATION_LANE,
        confirmed=True,
        environment=OPT_IN,
        run_secret=secret,
    )


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize(
    ("environment", "lane", "confirmed", "pattern"),
    [
        ({}, PRIVATE_VALIDATION_LANE, True, "environment_opt_in_required"),
        (OPT_IN, "public-fixture", True, "lane_opt_in_required"),
        (OPT_IN, PRIVATE_VALIDATION_LANE, False, "confirmation_required"),
    ],
)
def test_each_opt_in_gate_refuses_before_path_access_or_output_creation(
    tmp_path: Path,
    monkeypatch,
    environment,
    lane,
    confirmed,
    pattern,
):
    output = tmp_path / "must-not-exist"

    def path_access_forbidden(*args, **kwargs):
        raise AssertionError("path validation ran before the complete gate")

    monkeypatch.setattr(boundary, "validate_scan_paths", path_access_forbidden)
    with pytest.raises(PrivateValidationBoundaryError, match=pattern):
        scan_private_validation(
            input_directory=tmp_path / "not-opened-input",
            output_directory=output,
            question=ALPHA_QUESTION,
            lane=lane,
            confirmed=confirmed,
            environment=environment,
            run_secret=TEST_SECRET,
        )
    assert not output.exists()


def test_inspection_repeats_gate_before_input_or_run_access(tmp_path: Path, monkeypatch):
    def path_access_forbidden(*args, **kwargs):
        raise AssertionError("inspection path validation ran before the gate")

    monkeypatch.setattr(boundary, "validate_inspection_paths", path_access_forbidden)
    with pytest.raises(PrivateValidationBoundaryError, match="confirmation_required"):
        inspect_private_validation_candidate(
            input_directory=tmp_path / "not-opened-input",
            run_directory=tmp_path / "not-opened-run",
            candidate_id="pcandidate-public-test",
            lane=PRIVATE_VALIDATION_LANE,
            confirmed=False,
            environment=OPT_IN,
        )


def test_top_k_above_ten_refuses_before_input_access(tmp_path: Path, monkeypatch):
    def path_access_forbidden(*args, **kwargs):
        raise AssertionError("path validation ran for an invalid top-k")

    monkeypatch.setattr(boundary, "validate_scan_paths", path_access_forbidden)
    with pytest.raises(PrivateValidationBoundaryError, match="between_1_and_10"):
        scan_private_validation(
            input_directory=tmp_path / "not-opened-input",
            output_directory=tmp_path / "not-created-output",
            question=ALPHA_QUESTION,
            top_k=11,
            lane=PRIVATE_VALIDATION_LANE,
            confirmed=True,
            environment=OPT_IN,
            run_secret=TEST_SECRET,
        )


def test_internal_paths_symlinks_and_conflicting_paths_are_refused(
    root_dir: Path, tmp_path: Path
):
    external_pack = _copy_public_pack(root_dir, tmp_path / "pack")
    cases = [
        (root_dir / SNAPSHOT_RELATIVE, tmp_path / "internal-input-output", "repository_path_refused"),
        (external_pack, root_dir / "private-output-forbidden", "repository_path_refused"),
        (external_pack, external_pack / "nested-output", "input_output_relationship_refused"),
    ]
    for source, output, pattern in cases:
        with pytest.raises(PrivateValidationBoundaryError, match=pattern):
            _scan(source, output)
        assert not output.exists()

    input_link = tmp_path / "input-link"
    input_link.symlink_to(external_pack, target_is_directory=True)
    with pytest.raises(PrivateValidationBoundaryError, match="symlink_refused"):
        _scan(input_link, tmp_path / "linked-input-output")

    output_target = tmp_path / "output-target"
    output_target.mkdir()
    output_link = tmp_path / "output-link"
    output_link.symlink_to(output_target, target_is_directory=True)
    with pytest.raises(PrivateValidationBoundaryError, match="symlink_refused"):
        _scan(external_pack, output_link)


def test_scan_is_read_only_restrictive_and_contains_source_ids_only_in_mapping(
    root_dir: Path, tmp_path: Path
):
    pack = _copy_public_pack(root_dir, tmp_path / "pack")
    before = _inventory(pack)
    output = tmp_path / "run"
    result = _scan(pack, output)

    assert _inventory(pack) == before
    assert {item.relative_to(output).as_posix() for item in output.rglob("*") if item.is_file()} == EXPECTED_RUN_FILES
    assert stat.S_IMODE(output.stat().st_mode) == 0o700
    for directory in (output / "derived", output / "secrets", output / "state"):
        assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    for relative in EXPECTED_RUN_FILES:
        assert stat.S_IMODE((output / relative).stat().st_mode) == 0o600

    derived_and_state = "\n".join(
        (output / relative).read_text(encoding="utf-8")
        for relative in EXPECTED_RUN_FILES
        if relative != RESTRICTED_MAPPING
    )
    mapping = (output / RESTRICTED_MAPPING).read_text(encoding="utf-8")
    for identity in SOURCE_IDENTITIES:
        assert identity not in derived_and_state
    assert "contract-conversation-alpha" in mapping
    assert "contract-conversation-beta" in mapping
    assert ALPHA_QUESTION not in derived_and_state
    assert ALPHA_QUESTION not in mapping
    assert str(pack) not in derived_and_state
    assert str(output) not in derived_and_state
    assert result.candidate_ids
    assert all(item.startswith("pcandidate-") for item in result.candidate_ids)

    summary = json.loads((output / DERIVED_SUMMARY).read_text(encoding="utf-8"))
    assert summary["question_hash"].startswith("hmac-sha256:")
    assert summary["human_inspection_confirmed"] is False
    assert summary["provider_call_performed"] is False
    assert summary["drill_down_status"] == "inspection_required"
    assert summary["inspected_candidate_ids"] == []
    assert summary["selected_candidate_id"] is None


def test_same_secret_is_deterministic_and_different_secret_changes_pseudonyms(
    root_dir: Path, tmp_path: Path
):
    pack = _copy_public_pack(root_dir, tmp_path / "pack")
    first = _scan(pack, tmp_path / "first")
    repeat = _scan(pack, tmp_path / "repeat")
    other = _scan(pack, tmp_path / "other", secret=SECOND_SECRET)

    assert first.run_id == repeat.run_id
    assert first.candidate_ids == repeat.candidate_ids
    assert first.question_hash == repeat.question_hash
    for relative in EXPECTED_RUN_FILES:
        assert (tmp_path / "first" / relative).read_bytes() == (
            tmp_path / "repeat" / relative
        ).read_bytes()
    assert other.candidate_ids != first.candidate_ids
    assert other.question_hash != first.question_hash
    assert (
        PrivateRunPseudonymizer(TEST_SECRET).conversation("synthetic-public-id")
        == PrivateRunPseudonymizer(TEST_SECRET).conversation("synthetic-public-id")
    )
    assert (
        PrivateRunPseudonymizer(TEST_SECRET).conversation("synthetic-public-id")
        != PrivateRunPseudonymizer(SECOND_SECRET).conversation("synthetic-public-id")
    )


def test_pseudonym_collision_fails_closed(monkeypatch):
    class FixedDigest:
        def hexdigest(self):
            return "0" * 64

    monkeypatch.setattr(pseudonym_module.hmac, "new", lambda *args, **kwargs: FixedDigest())
    pseudonymizer = PrivateRunPseudonymizer(TEST_SECRET)
    pseudonymizer.conversation("first-synthetic-source")
    with pytest.raises(pseudonym_module.PseudonymizationError, match="collision"):
        pseudonymizer.conversation("second-synthetic-source")


def test_alpha_and_beta_questions_reverse_ranking_with_same_test_secret(
    root_dir: Path, tmp_path: Path
):
    pack = _copy_public_pack(root_dir, tmp_path / "pack")
    alpha = _scan(pack, tmp_path / "alpha", ALPHA_QUESTION)
    beta = _scan(pack, tmp_path / "beta", BETA_QUESTION)
    alpha_candidates = _jsonl(tmp_path / "alpha" / DERIVED_CANDIDATES)
    beta_candidates = _jsonl(tmp_path / "beta" / DERIVED_CANDIDATES)

    assert [item["pseudonymous_conversation_id"] for item in alpha_candidates] == list(
        reversed([item["pseudonymous_conversation_id"] for item in beta_candidates])
    )
    assert alpha.candidate_scores == (4.25, 3.0)
    assert beta.candidate_scores == (4.25, 3.0)
    assert all(
        "matched_terms=" not in reason
        for item in alpha_candidates + beta_candidates
        for reason in item["reasons"]
    )


def test_inspect_resolves_only_one_candidate_and_never_mutates_run_state(
    root_dir: Path, tmp_path: Path
):
    pack = _copy_public_pack(root_dir, tmp_path / "pack")
    output = tmp_path / "run"
    scan = _scan(pack, output)
    before = _inventory(output)
    selected = scan.candidate_ids[0]
    other = scan.candidate_ids[1]

    inspected = inspect_private_validation_candidate(
        input_directory=pack,
        run_directory=output,
        candidate_id=selected,
        lane=PRIVATE_VALIDATION_LANE,
        confirmed=True,
        environment=OPT_IN,
    )
    assert inspected["candidate_id"] == selected
    assert inspected["message_count"] == 2
    assert all(
        message["evidence_ref"].startswith("evidence://pconv-")
        for message in inspected["messages"]
    )
    assert other not in json.dumps(inspected)
    assert inspected["human_inspection_confirmed"] is False
    assert inspected["inspected_candidate_ids_mutated"] is False
    assert _inventory(output) == before

    candidates = _jsonl(output / DERIVED_CANDIDATES)
    for candidate in candidates:
        resolved = inspect_private_validation_candidate(
            input_directory=pack,
            run_directory=output,
            candidate_id=candidate["candidate_id"],
            lane=PRIVATE_VALIDATION_LANE,
            confirmed=True,
            environment=OPT_IN,
        )
        assert [item["evidence_ref"] for item in resolved["messages"]] == candidate[
            "evidence_refs"
        ]
    assert _inventory(output) == before

    with pytest.raises(PrivateValidationBoundaryError, match="candidate_must_resolve_once"):
        inspect_private_validation_candidate(
            input_directory=pack,
            run_directory=output,
            candidate_id="pcandidate-absent",
            lane=PRIVATE_VALIDATION_LANE,
            confirmed=True,
            environment=OPT_IN,
        )


def test_tampered_artifact_or_pack_fingerprint_is_refused(
    root_dir: Path, tmp_path: Path
):
    pack = _copy_public_pack(root_dir, tmp_path / "pack")
    output = tmp_path / "run"
    scan = _scan(pack, output)
    candidate_path = output / DERIVED_CANDIDATES
    candidate_path.write_text(candidate_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(PrivateValidationBoundaryError, match="artifact_hash_mismatch"):
        inspect_private_validation_candidate(
            input_directory=pack,
            run_directory=output,
            candidate_id=scan.candidate_ids[0],
            lane=PRIVATE_VALIDATION_LANE,
            confirmed=True,
            environment=OPT_IN,
        )


def test_concurrent_pack_mutation_aborts_without_published_output(
    root_dir: Path, tmp_path: Path, monkeypatch
):
    pack = _copy_public_pack(root_dir, tmp_path / "pack")
    output = tmp_path / "run"
    original = reader_module._read_jsonl
    mutated = False

    def mutate_after_first_read(*args, **kwargs):
        nonlocal mutated
        records = original(*args, **kwargs)
        if not mutated:
            audit = pack / "90_Evidence/parse_audit.json"
            audit.write_text(audit.read_text(encoding="utf-8") + " ", encoding="utf-8")
            mutated = True
        return records

    monkeypatch.setattr(reader_module, "_read_jsonl", mutate_after_first_read)
    with pytest.raises(PrivateValidationBoundaryError, match="input_validation_failed"):
        _scan(pack, output)
    assert not output.exists()


def test_atomic_store_failure_removes_partial_run(
    root_dir: Path, tmp_path: Path, monkeypatch
):
    pack = _copy_public_pack(root_dir, tmp_path / "pack")
    output = tmp_path / "run"
    original = boundary._atomic_write
    calls = 0

    def fail_second_write(path: Path, content: str):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise PrivateValidationBoundaryError("synthetic_atomic_failure")
        return original(path, content)

    monkeypatch.setattr(boundary, "_atomic_write", fail_second_write)
    with pytest.raises(PrivateValidationBoundaryError, match="synthetic_atomic_failure"):
        _scan(pack, output)
    assert not output.exists()


def test_cli_console_is_aggregate_and_artifact_scope_is_bounded(
    root_dir: Path, tmp_path: Path
):
    pack = _copy_public_pack(root_dir, tmp_path / "pack")
    output = tmp_path / "run"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "conversation_pattern_forge.private_validation_boundary",
            "scan",
            "--lane",
            PRIVATE_VALIDATION_LANE,
            "--confirm-private-validation",
            "--input",
            str(pack),
            "--output",
            str(output),
            "--question",
            ALPHA_QUESTION,
            "--top-k",
            "10",
        ],
        cwd=root_dir,
        env={**os.environ, "PYTHONPATH": "src", PRIVATE_VALIDATION_ENV: "1"},
        text=True,
        capture_output=True,
        check=True,
    )
    report = json.loads(completed.stdout)
    assert report == {
        "candidate_count": 2,
        "operation": "scan",
        "provider_call_performed": False,
        "run_id": report["run_id"],
        "status": "complete",
        "top_k": 10,
    }
    console = completed.stdout + completed.stderr
    assert ALPHA_QUESTION not in console
    assert str(pack) not in console
    assert str(output) not in console
    assert all(identity not in console for identity in SOURCE_IDENTITIES)
    forbidden = (
        "approval",
        "frozen",
        "episode",
        "occurrence",
        "pattern",
        "assessment",
        "workflow",
        "skill",
        "streamlit",
        "provider_artifact",
    )
    assert all(not any(term in relative.lower() for term in forbidden) for relative in EXPECTED_RUN_FILES)


@pytest.mark.parametrize(
    ("mutation", "pattern"),
    [
        ("duplicate", "evidence_mapping_must_resolve_once"),
        ("remove", "evidence_mapping_must_resolve_once"),
        ("incoherent", "message_mapping_incoherent"),
    ],
)
def test_mapping_resolution_failures_close_after_integrity_is_resealed(
    root_dir: Path, tmp_path: Path, mutation: str, pattern: str
):
    pack = _copy_public_pack(root_dir, tmp_path / "pack")
    output = tmp_path / "run"
    scan = _scan(pack, output)
    mapping_path = output / RESTRICTED_MAPPING
    manifest_path = output / RUN_MANIFEST
    mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    selected = scan.candidate_ids[0]
    candidate = next(
        item for item in mapping["candidates"] if item["pseudonymous_candidate_id"] == selected
    )
    conversation = next(
        item
        for item in mapping["conversations"]
        if item["pseudonymous_conversation_id"] == candidate["pseudonymous_conversation_id"]
    )
    if mutation == "duplicate":
        conversation["messages"].append(dict(conversation["messages"][0]))
    elif mutation == "remove":
        del conversation["messages"][0]
    else:
        conversation["messages"][0]["pseudonymous_message_id"] = "pmsg-incoherent"
    mapping_path.write_text(json.dumps(mapping, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(mapping_path, 0o600)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifact_hashes"][RESTRICTED_MAPPING] = (
        "sha256:" + hashlib.sha256(mapping_path.read_bytes()).hexdigest()
    )
    manifest_base = {key: value for key, value in manifest.items() if key != "integrity_tag"}
    secret = bytes.fromhex(mapping["run_secret_hex"])
    manifest["integrity_tag"] = "hmac-sha256:" + hmac.new(
        secret,
        canonical_json(manifest_base).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(manifest_path, 0o600)

    with pytest.raises(PrivateValidationBoundaryError, match=pattern):
        inspect_private_validation_candidate(
            input_directory=pack,
            run_directory=output,
            candidate_id=selected,
            lane=PRIVATE_VALIDATION_LANE,
            confirmed=True,
            environment=OPT_IN,
        )
