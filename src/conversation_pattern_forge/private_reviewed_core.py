"""Review one canonical private ranking and stop after ComparableOccurrence.

This boundary never compiles a question or ranks a corpus.  Public tests exercise
it only with an external copy of the pinned synthetic Parser V1.4 fixture.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import conversation_pattern_forge.adapters.parser_pack_v14 as parser_v14
import conversation_pattern_forge.private_review_preview as private_preview
import conversation_pattern_forge.private_validation_boundary as boundary
from conversation_pattern_forge.adapters.parser_pack_v14_normalizer import (
    NORMALIZER_VERSION,
    ParserPackV14Normalizer,
)
from conversation_pattern_forge.core.episodes import (
    EPISODE_EXTRACTOR_VERSION,
    Episode,
    extract_episodes,
)
from conversation_pattern_forge.core.occurrences import (
    NORMALIZATION_VERSION,
    ComparableOccurrence,
    normalize_episodes,
)
from conversation_pattern_forge.discovery.corpus_approval import ApprovalPermissions
from conversation_pattern_forge.privacy.frozen_slice import FrozenEvidenceSlice
from conversation_pattern_forge.privacy.run_pseudonymization import (
    PSEUDONYMIZER_VERSION,
    PrivateRunPseudonymizer,
    PseudonymizationError,
)
from conversation_pattern_forge.privacy.sharing_policy import safe_demo_mode_enabled
from conversation_pattern_forge.review.candidate_review import (
    CandidateReviewEvent,
    CandidateReviewLedger,
    EffectiveCandidateState,
)
from conversation_pattern_forge.serialization import canonical_hash, canonical_json, pretty_json


BOUNDARY_VERSION = "private-reviewed-core/1.0.0"
SESSION_VERSION = "private-review-session/1.0.0"
APPROVAL_VERSION = "reviewed-selection-approval/1.0.0"
RECEIPT_VERSION = "private-review-approval-receipt/1.0.0"
MATERIALIZER_VERSION = "private-selected-evidence-materializer/1.0.0"

SESSION_FILE = "state/review_session.json"
LEDGER_FILE = "state/review_ledger.json"
MANIFEST_FILE = "state/private_reviewed_core_manifest.json"
RECEIPT_FILE = "derived/review_approval_receipt.json"
APPROVAL_FILE = "derived/local_analysis_approval.json"
SLICE_FILE = "derived/frozen_evidence_slice.json"
EPISODES_FILE = "derived/episodes.jsonl"
OCCURRENCES_FILE = "derived/comparable_occurrences.jsonl"

PREPARED_FILES = frozenset({SESSION_FILE, LEDGER_FILE, MANIFEST_FILE})
CORE_FILES = frozenset(
    {RECEIPT_FILE, APPROVAL_FILE, SLICE_FILE, EPISODES_FILE, OCCURRENCES_FILE}
)


class PrivateReviewedCoreError(RuntimeError):
    """Console-safe failure containing no private value or path."""


def _fail(code: str) -> PrivateReviewedCoreError:
    return PrivateReviewedCoreError(f"private_reviewed_core:{code}")


def _is_hash(value: object) -> bool:
    if not isinstance(value, str) or not value.startswith("sha256:"):
        return False
    digest = value.removeprefix("sha256:")
    return len(digest) == 64 and all(character in "0123456789abcdef" for character in digest)


def _file_hash(content: str) -> str:
    return "sha256:" + hashlib.sha256(content.encode("utf-8")).hexdigest()


def _jsonl(values: tuple[Any, ...]) -> str:
    return "".join(canonical_json(item.to_dict()) + "\n" for item in values)


def _require_entry_gate(
    *,
    lane: str | None,
    confirmed: bool,
    environment: Mapping[str, str] | None,
) -> None:
    boundary.require_private_validation_opt_in(
        lane=lane,
        confirmed=confirmed,
        environment=environment,
    )
    if not safe_demo_mode_enabled():
        raise _fail("safe_demo_mode_required")


@dataclass(frozen=True, slots=True)
class PrivateReviewSession:
    review_session_id: str
    ranking_run_id: str
    ranking_manifest_hash: str
    candidate_artifact_hash: str
    pack_fingerprint: str
    ordered_candidate_ids: tuple[str, ...]
    created_at: str
    source_class: str = boundary.SOURCE_CLASS
    contract_version: str = SESSION_VERSION

    def __post_init__(self) -> None:
        if not self.review_session_id or not self.ranking_run_id or not self.created_at:
            raise ValueError("private review session identity and timestamp are required")
        if not all(
            _is_hash(value)
            for value in (
                self.ranking_manifest_hash,
                self.candidate_artifact_hash,
                self.pack_fingerprint,
            )
        ):
            raise ValueError("private review session hashes are invalid")
        if (
            not self.ordered_candidate_ids
            or len(set(self.ordered_candidate_ids)) != len(self.ordered_candidate_ids)
            or any(not item.startswith("pcandidate-") for item in self.ordered_candidate_ids)
        ):
            raise ValueError("private review session requires unique pseudonymous candidates")
        if self.source_class != boundary.SOURCE_CLASS or self.contract_version != SESSION_VERSION:
            raise ValueError("unsupported private review session contract")

    @classmethod
    def create(
        cls,
        *,
        ranking_run_id: str,
        ranking_manifest_hash: str,
        candidate_artifact_hash: str,
        pack_fingerprint: str,
        ordered_candidate_ids: tuple[str, ...],
        created_at: str,
    ) -> "PrivateReviewSession":
        seed = {
            "ranking_run_id": ranking_run_id,
            "ranking_manifest_hash": ranking_manifest_hash,
            "candidate_artifact_hash": candidate_artifact_hash,
            "pack_fingerprint": pack_fingerprint,
            "ordered_candidate_ids": list(ordered_candidate_ids),
            "created_at": created_at,
            "source_class": boundary.SOURCE_CLASS,
            "contract_version": SESSION_VERSION,
        }
        return cls(
            review_session_id=(
                "private-review-session-"
                + canonical_hash(seed).removeprefix("sha256:")[:20]
            ),
            ranking_run_id=ranking_run_id,
            ranking_manifest_hash=ranking_manifest_hash,
            candidate_artifact_hash=candidate_artifact_hash,
            pack_fingerprint=pack_fingerprint,
            ordered_candidate_ids=ordered_candidate_ids,
            created_at=created_at,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "review_session_id": self.review_session_id,
            "ranking_run_id": self.ranking_run_id,
            "ranking_manifest_hash": self.ranking_manifest_hash,
            "candidate_artifact_hash": self.candidate_artifact_hash,
            "pack_fingerprint": self.pack_fingerprint,
            "ordered_candidate_ids": list(self.ordered_candidate_ids),
            "created_at": self.created_at,
            "source_class": self.source_class,
            "contract_version": self.contract_version,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "PrivateReviewSession":
        required = {
            "review_session_id",
            "ranking_run_id",
            "ranking_manifest_hash",
            "candidate_artifact_hash",
            "pack_fingerprint",
            "ordered_candidate_ids",
            "created_at",
            "source_class",
            "contract_version",
        }
        if set(value) != required or not isinstance(value["ordered_candidate_ids"], list):
            raise ValueError("private review session serialization is invalid")
        return cls(**{**value, "ordered_candidate_ids": tuple(value["ordered_candidate_ids"])})


@dataclass(frozen=True, slots=True)
class ReviewedSelectionApproval:
    approval_id: str
    selection_scope_id: str
    ranking_run_id: str
    approved_candidate_ids: tuple[str, ...]
    permissions: ApprovalPermissions
    approved_at: str
    approval_hash: str
    contract_version: str = APPROVAL_VERSION

    def hash_payload(self) -> dict[str, Any]:
        return {
            "approval_id": self.approval_id,
            "selection_scope_id": self.selection_scope_id,
            "ranking_run_id": self.ranking_run_id,
            "approved_candidate_ids": list(self.approved_candidate_ids),
            "permissions": self.permissions.to_dict(),
            "approved_at": self.approved_at,
            "contract_version": self.contract_version,
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self.hash_payload(), "approval_hash": self.approval_hash}

    def verify_hash(self) -> bool:
        return self.approval_hash == canonical_hash(self.hash_payload())

    @classmethod
    def create(
        cls,
        *,
        ranking_run_id: str,
        candidate_artifact_hash: str,
        approved_candidate_ids: tuple[str, ...],
        approved_at: str,
    ) -> "ReviewedSelectionApproval":
        if not approved_at or not approved_candidate_ids:
            raise ValueError("reviewed selection approval requires candidates and timestamp")
        scope_seed = {
            "ranking_run_id": ranking_run_id,
            "candidate_artifact_hash": candidate_artifact_hash,
            "approved_candidate_ids": list(approved_candidate_ids),
            "contract_version": APPROVAL_VERSION,
        }
        selection_scope_id = (
            "reviewed-selection-"
            + canonical_hash(scope_seed).removeprefix("sha256:")[:20]
        )
        approval_seed = {**scope_seed, "selection_scope_id": selection_scope_id, "approved_at": approved_at}
        approval_id = (
            "private-local-approval-"
            + canonical_hash(approval_seed).removeprefix("sha256:")[:20]
        )
        permissions = ApprovalPermissions(approved_for_local_analysis=True)
        provisional = cls(
            approval_id=approval_id,
            selection_scope_id=selection_scope_id,
            ranking_run_id=ranking_run_id,
            approved_candidate_ids=approved_candidate_ids,
            permissions=permissions,
            approved_at=approved_at,
            approval_hash="sha256:" + "0" * 64,
        )
        return cls(
            approval_id=approval_id,
            selection_scope_id=selection_scope_id,
            ranking_run_id=ranking_run_id,
            approved_candidate_ids=approved_candidate_ids,
            permissions=permissions,
            approved_at=approved_at,
            approval_hash=canonical_hash(provisional.hash_payload()),
        )


@dataclass(frozen=True, slots=True)
class PrivateReviewApprovalReceipt:
    receipt_id: str
    ranking_run_id: str
    ranking_manifest_hash: str
    review_session_id: str
    review_ledger_hash: str
    approval: ReviewedSelectionApproval
    receipt_hash: str
    contract_version: str = RECEIPT_VERSION

    def hash_payload(self) -> dict[str, Any]:
        return {
            "receipt_id": self.receipt_id,
            "ranking_run_id": self.ranking_run_id,
            "ranking_manifest_hash": self.ranking_manifest_hash,
            "review_session_id": self.review_session_id,
            "review_ledger_hash": self.review_ledger_hash,
            "approval": self.approval.to_dict(),
            "contract_version": self.contract_version,
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self.hash_payload(), "receipt_hash": self.receipt_hash}

    def verify_hash(self) -> bool:
        return self.approval.verify_hash() and self.receipt_hash == canonical_hash(
            self.hash_payload()
        )

    @classmethod
    def create(
        cls,
        *,
        session: PrivateReviewSession,
        ledger_hash: str,
        approval: ReviewedSelectionApproval,
    ) -> "PrivateReviewApprovalReceipt":
        seed = {
            "ranking_run_id": session.ranking_run_id,
            "ranking_manifest_hash": session.ranking_manifest_hash,
            "review_session_id": session.review_session_id,
            "review_ledger_hash": ledger_hash,
            "approval_hash": approval.approval_hash,
            "contract_version": RECEIPT_VERSION,
        }
        receipt_id = (
            "private-review-receipt-"
            + canonical_hash(seed).removeprefix("sha256:")[:20]
        )
        provisional = cls(
            receipt_id=receipt_id,
            ranking_run_id=session.ranking_run_id,
            ranking_manifest_hash=session.ranking_manifest_hash,
            review_session_id=session.review_session_id,
            review_ledger_hash=ledger_hash,
            approval=approval,
            receipt_hash="sha256:" + "0" * 64,
        )
        return cls(
            receipt_id=receipt_id,
            ranking_run_id=session.ranking_run_id,
            ranking_manifest_hash=session.ranking_manifest_hash,
            review_session_id=session.review_session_id,
            review_ledger_hash=ledger_hash,
            approval=approval,
            receipt_hash=canonical_hash(provisional.hash_payload()),
        )


@dataclass(frozen=True, slots=True)
class LoadedReviewRun:
    path: Path
    session: PrivateReviewSession
    ledger: CandidateReviewLedger
    manifest: dict[str, Any]


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise _fail("invalid_json_artifact") from error
    if not isinstance(value, dict):
        raise _fail("object_artifact_required")
    return value


def _private_ledger_from_dict(value: dict[str, Any]) -> CandidateReviewLedger:
    if set(value) != {"session", "events", "ledger_hash"}:
        raise ValueError("private review ledger serialization is invalid")
    session = PrivateReviewSession.from_dict(value["session"])
    events = tuple(CandidateReviewEvent.from_dict(item) for item in value["events"])
    ledger = CandidateReviewLedger(session=session, events=events)  # type: ignore[arg-type]
    ledger.verify_integrity()
    if value["ledger_hash"] != ledger.ledger_hash:
        raise ValueError("private review ledger declared hash mismatch")
    return ledger


def _regular_private_file(path: Path) -> None:
    try:
        mode = os.lstat(path).st_mode
    except OSError as error:
        raise _fail("required_artifact_missing") from error
    if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
        raise _fail("required_artifact_plain_file_required")
    if mode & 0o077:
        raise _fail("permissions_too_open")


def _private_directory(path: Path) -> None:
    try:
        mode = os.lstat(path).st_mode
    except OSError as error:
        raise _fail("required_directory_missing") from error
    if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
        raise _fail("plain_directory_required")
    if mode & 0o077:
        raise _fail("permissions_too_open")


def _atomic_write(path: Path, content: str) -> None:
    temporary = path.parent / f".{path.name}.tmp-{secrets.token_hex(8)}"
    descriptor: int | None = None
    try:
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            descriptor = None
            handle.write(content.encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        os.chmod(path, 0o600)
    except OSError as error:
        if descriptor is not None:
            os.close(descriptor)
        temporary.unlink(missing_ok=True)
        raise _fail("atomic_write_failed") from error


def _ranking_binding(run: Path) -> tuple[dict[str, Any], dict[str, Any], tuple[dict[str, Any], ...]]:
    (
        manifest,
        mapping,
        _summary,
        _drill_down,
        candidates,
        _warnings,
    ) = private_preview._load_verified_ranking(run)  # noqa: SLF001
    return manifest, mapping, candidates


def _manifest_payload(
    *,
    status: str,
    session: PrivateReviewSession,
    ledger: CandidateReviewLedger,
    artifact_contents: dict[str, str],
    core_lineage: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = {
        "contract_version": BOUNDARY_VERSION,
        "status": status,
        "ranking_run_id": session.ranking_run_id,
        "ranking_manifest_hash": session.ranking_manifest_hash,
        "candidate_artifact_hash": session.candidate_artifact_hash,
        "pack_fingerprint": session.pack_fingerprint,
        "review_session_id": session.review_session_id,
        "review_ledger_hash": ledger.ledger_hash,
        "ordered_candidate_ids": list(session.ordered_candidate_ids),
        "artifact_hashes": {
            name: _file_hash(content) for name, content in sorted(artifact_contents.items())
        },
        "versions": {
            "boundary": BOUNDARY_VERSION,
            "review_session": SESSION_VERSION,
            "review_events": ledger.events[0].contract_version if ledger.events else "candidate-review/1.0.0",
            "pseudonymizer": PSEUDONYMIZER_VERSION,
            "materializer": MATERIALIZER_VERSION,
            "episode_extractor": EPISODE_EXTRACTOR_VERSION,
            "occurrence_normalizer": NORMALIZATION_VERSION,
        },
        "lineage": {
            "ranking_run_id": session.ranking_run_id,
            "ranking_manifest_hash": session.ranking_manifest_hash,
            "candidate_artifact_hash": session.candidate_artifact_hash,
            "review_session_id": session.review_session_id,
            "review_ledger_hash": ledger.ledger_hash,
            **(core_lineage or {}),
        },
        "safe_demo_mode": True,
        "human_actions_inferred": False,
        "provider_call_performed": False,
    }
    return {**payload, "manifest_hash": canonical_hash(payload)}


def _render_manifest(**kwargs: Any) -> str:
    return pretty_json(_manifest_payload(**kwargs))


def _create_review_directory(output: Path, contents: dict[str, str]) -> None:
    temporary = Path(output.parent) / f".{output.name}.tmp-{secrets.token_hex(8)}"
    published = False
    try:
        temporary.mkdir(mode=0o700)
        (temporary / "state").mkdir(mode=0o700)
        for relative, content in sorted(contents.items()):
            target = temporary / relative
            _atomic_write(target, content)
        if output.exists() or output.is_symlink():
            raise _fail("output_collision")
        os.rename(temporary, output)
        published = True
    except (OSError, PrivateReviewedCoreError) as error:
        if isinstance(error, PrivateReviewedCoreError):
            raise
        raise _fail("prepare_publication_failed") from error
    finally:
        if not published and temporary.exists() and not temporary.is_symlink():
            shutil.rmtree(temporary)


def _validate_prepare_paths(ranking_run: Path, output: Path) -> tuple[Path, Path]:
    root = boundary.repository_root().resolve()
    run = boundary._validate_external_existing_directory(  # noqa: SLF001
        ranking_run, root=root, code="run"
    )
    destination = boundary._validate_external_new_output(output, root=root)  # noqa: SLF001
    if boundary._is_within(run, destination) or boundary._is_within(destination, run):  # noqa: SLF001
        raise _fail("ranking_review_relationship_refused")
    return run, destination


def _load_review_run(review_directory: Path, ranking_run: Path) -> LoadedReviewRun:
    root = boundary.repository_root().resolve()
    review = boundary._validate_external_existing_directory(  # noqa: SLF001
        review_directory, root=root, code="review"
    )
    if boundary._is_within(review, ranking_run) or boundary._is_within(ranking_run, review):  # noqa: SLF001
        raise _fail("ranking_review_relationship_refused")
    _private_directory(review)
    _private_directory(review / "state")
    _regular_private_file(review / MANIFEST_FILE)
    manifest = _read_json(review / MANIFEST_FILE)
    status = manifest.get("status")
    if status not in {"review_pending", "review_in_progress", "core_complete"}:
        raise _fail("review_status_invalid")
    expected = PREPARED_FILES | (CORE_FILES if status == "core_complete" else frozenset())
    expected_directories = {"state"}
    if status == "core_complete":
        expected_directories.add("derived")
    actual_files: set[str] = set()
    actual_directories: set[str] = set()
    for item in review.rglob("*"):
        relative = item.relative_to(review).as_posix()
        mode = os.lstat(item).st_mode
        if stat.S_ISLNK(mode):
            raise _fail("review_symlink_refused")
        if stat.S_ISDIR(mode):
            actual_directories.add(relative)
        elif stat.S_ISREG(mode):
            actual_files.add(relative)
        else:
            raise _fail("review_special_file_refused")
    if actual_files != expected or actual_directories != expected_directories:
        raise _fail("review_artifact_set_mismatch")
    for relative in expected:
        _regular_private_file(review / relative)
    for relative in expected_directories:
        _private_directory(review / relative)
    payload = {key: value for key, value in manifest.items() if key != "manifest_hash"}
    if manifest.get("manifest_hash") != canonical_hash(payload):
        raise _fail("review_manifest_hash_mismatch")
    artifact_hashes = manifest.get("artifact_hashes")
    if not isinstance(artifact_hashes, dict) or set(artifact_hashes) != expected - {MANIFEST_FILE}:
        raise _fail("review_manifest_artifact_set_mismatch")
    for relative, expected_hash in artifact_hashes.items():
        if boundary._sha256_file(review / relative) != expected_hash:  # noqa: SLF001
            raise _fail("review_artifact_hash_mismatch")
    try:
        session = PrivateReviewSession.from_dict(_read_json(review / SESSION_FILE))
        ledger = _private_ledger_from_dict(_read_json(review / LEDGER_FILE))
    except ValueError as error:
        raise _fail("review_contract_invalid") from error
    if ledger.session != session or manifest.get("review_ledger_hash") != ledger.ledger_hash:
        raise _fail("review_ledger_binding_mismatch")
    ranking_manifest, _mapping, candidates = _ranking_binding(ranking_run)
    candidate_ids = tuple(item["candidate_id"] for item in candidates)
    current_binding = {
        "ranking_run_id": ranking_manifest["run_id"],
        "ranking_manifest_hash": boundary._sha256_file(ranking_run / boundary.RUN_MANIFEST),  # noqa: SLF001
        "candidate_artifact_hash": ranking_manifest["artifact_hashes"][boundary.DERIVED_CANDIDATES],
        "pack_fingerprint": ranking_manifest["pack_fingerprint"],
        "ordered_candidate_ids": list(candidate_ids),
    }
    if any(manifest.get(key) != value for key, value in current_binding.items()):
        raise _fail("canonical_ranking_binding_mismatch")
    if session.ordered_candidate_ids != candidate_ids:
        raise _fail("review_candidate_order_mismatch")
    return LoadedReviewRun(path=review, session=session, ledger=ledger, manifest=manifest)


def prepare_private_reviewed_core(
    *,
    ranking_run: Path,
    output_directory: Path,
    created_at: str,
    lane: str | None,
    confirmed: bool,
    environment: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    _require_entry_gate(lane=lane, confirmed=confirmed, environment=environment)
    if not isinstance(created_at, str) or not created_at:
        raise _fail("created_at_required")
    run, output = _validate_prepare_paths(ranking_run, output_directory)
    manifest, _mapping, candidates = _ranking_binding(run)
    candidate_ids = tuple(item["candidate_id"] for item in candidates)
    session = PrivateReviewSession.create(
        ranking_run_id=manifest["run_id"],
        ranking_manifest_hash=boundary._sha256_file(run / boundary.RUN_MANIFEST),  # noqa: SLF001
        candidate_artifact_hash=manifest["artifact_hashes"][boundary.DERIVED_CANDIDATES],
        pack_fingerprint=manifest["pack_fingerprint"],
        ordered_candidate_ids=candidate_ids,
        created_at=created_at,
    )
    ledger = CandidateReviewLedger(session=session)  # type: ignore[arg-type]
    session_content = pretty_json(session.to_dict())
    ledger_content = pretty_json(ledger.to_dict())
    artifacts = {SESSION_FILE: session_content, LEDGER_FILE: ledger_content}
    manifest_content = _render_manifest(
        status="review_pending",
        session=session,
        ledger=ledger,
        artifact_contents=artifacts,
    )
    _create_review_directory(output, {**artifacts, MANIFEST_FILE: manifest_content})
    return {
        "operation": "prepare_private_reviewed_core",
        "status": "review_pending",
        "ranking_run_id": session.ranking_run_id,
        "review_session_id": session.review_session_id,
        "candidate_count": len(candidate_ids),
        "event_count": 0,
        "human_actions_inferred": False,
        "provider_call_performed": False,
    }


def record_private_review_event(
    *,
    ranking_run: Path,
    review_directory: Path,
    candidate_id: str,
    action: str,
    recorded_at: str,
    lane: str | None,
    confirmed: bool,
    classification: str | None = None,
    human_rationale: str | None = None,
    environment: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    _require_entry_gate(lane=lane, confirmed=confirmed, environment=environment)
    root = boundary.repository_root().resolve()
    run = boundary._validate_external_existing_directory(  # noqa: SLF001
        ranking_run, root=root, code="run"
    )
    state = _load_review_run(review_directory, run)
    if state.manifest["status"] == "core_complete":
        raise _fail("completed_review_is_immutable")
    try:
        updated = state.ledger.append(
            candidate_id=candidate_id,
            action=action,
            classification=classification,
            recorded_at=recorded_at,
            human_rationale=human_rationale,
        )
    except ValueError as error:
        raise _fail("review_transition_invalid") from error
    session_content = (state.path / SESSION_FILE).read_text(encoding="utf-8")
    ledger_content = pretty_json(updated.to_dict())
    artifacts = {SESSION_FILE: session_content, LEDGER_FILE: ledger_content}
    manifest_content = _render_manifest(
        status="review_in_progress",
        session=state.session,
        ledger=updated,
        artifact_contents=artifacts,
    )
    _atomic_write(state.path / LEDGER_FILE, ledger_content)
    _atomic_write(state.path / MANIFEST_FILE, manifest_content)
    effective = next(
        item for item in updated.effective_states() if item.candidate_id == candidate_id
    )
    return {
        "operation": "record_private_review_event",
        "status": "recorded",
        "event_count": len(updated.events),
        "review_ledger_hash": updated.ledger_hash,
        "candidate_id": candidate_id,
        "effective_state": effective.state.value,
        "approval_created": False,
        "provider_call_performed": False,
    }


def _selected_candidate_ids(ledger: CandidateReviewLedger) -> tuple[str, ...]:
    selected = {
        item.candidate_id
        for item in ledger.effective_states()
        if item.state is EffectiveCandidateState.SELECTED
    }
    return tuple(item for item in ledger.session.ordered_candidate_ids if item in selected)


def _mapping_rows(
    mapping: dict[str, Any],
    selected_candidate_ids: tuple[str, ...],
) -> tuple[dict[str, Any], ...]:
    candidates = mapping.get("candidates")
    conversations = mapping.get("conversations")
    if not isinstance(candidates, list) or not isinstance(conversations, list):
        raise _fail("restricted_mapping_invalid")
    rows: list[dict[str, Any]] = []
    for candidate_id in selected_candidate_ids:
        candidate_matches = [
            item for item in candidates
            if isinstance(item, dict) and item.get("pseudonymous_candidate_id") == candidate_id
        ]
        if len(candidate_matches) != 1:
            raise _fail("selected_candidate_mapping_must_resolve_once")
        candidate = candidate_matches[0]
        conversation_matches = [
            item for item in conversations
            if isinstance(item, dict)
            and item.get("pseudonymous_conversation_id")
            == candidate.get("pseudonymous_conversation_id")
        ]
        if len(conversation_matches) != 1:
            raise _fail("selected_conversation_mapping_must_resolve_once")
        rows.append({"candidate": candidate, "conversation": conversation_matches[0]})
    return tuple(rows)


def _branch_reference(
    value: str | None,
    *,
    emitted_messages: dict[str, str],
    pseudonymizer: PrivateRunPseudonymizer,
    source_conversation_id: str,
) -> str | None:
    if value is None:
        return None
    if value in emitted_messages:
        return emitted_messages[value]
    return pseudonymizer.mapping_node_reference(source_conversation_id, value)


def _materialize_selected_records(
    *,
    pack: Any,
    ranked_candidates: tuple[dict[str, Any], ...],
    mapping: dict[str, Any],
    selected_candidate_ids: tuple[str, ...],
    approval: ReviewedSelectionApproval,
    receipt: PrivateReviewApprovalReceipt,
    session: PrivateReviewSession,
    ledger_hash: str,
) -> tuple[dict[str, Any], ...]:
    try:
        pseudonymizer = PrivateRunPseudonymizer(bytes.fromhex(mapping["run_secret_hex"]))
    except (KeyError, TypeError, ValueError, PseudonymizationError) as error:
        raise _fail("restricted_mapping_invalid") from error
    ranked_by_id = {item["candidate_id"]: item for item in ranked_candidates}
    rows = _mapping_rows(mapping, selected_candidate_ids)
    records: list[dict[str, Any]] = []
    for candidate_id, row in zip(selected_candidate_ids, rows, strict=True):
        candidate = ranked_by_id.get(candidate_id)
        candidate_mapping = row["candidate"]
        conversation_mapping = row["conversation"]
        source_conversation_id = conversation_mapping.get("source_conversation_id")
        pseudonymous_conversation_id = conversation_mapping.get("pseudonymous_conversation_id")
        if (
            candidate is None
            or not isinstance(source_conversation_id, str)
            or not isinstance(pseudonymous_conversation_id, str)
            or candidate.get("pseudonymous_conversation_id") != pseudonymous_conversation_id
            or candidate_mapping.get("source_conversation_id") != source_conversation_id
            or pseudonymizer.conversation(source_conversation_id) != pseudonymous_conversation_id
        ):
            raise _fail("selected_identity_mapping_incoherent")
        conversations = [
            item for item in pack.conversations
            if item.source_identity is not None
            and item.source_identity.conversation_id == source_conversation_id
        ]
        if len(conversations) != 1:
            raise _fail("selected_source_conversation_must_resolve_once")
        conversation = conversations[0]
        message_mapping = conversation_mapping.get("messages")
        if not isinstance(message_mapping, list):
            raise _fail("selected_message_mapping_invalid")
        emitted_messages: dict[str, str] = {}
        for message in conversation.messages:
            matches = [
                item for item in message_mapping
                if isinstance(item, dict) and item.get("corpus_message_id") == message.message_id
            ]
            if len(matches) != 1 or message.source_identity is None:
                raise _fail("selected_message_mapping_must_resolve_once")
            mapped = matches[0]
            calculated = pseudonymizer.message(
                source_conversation_id,
                source_message_id=message.source_identity.message_id,
                source_node_id=message.source_identity.node_id or "",
            )
            if calculated != mapped.get("pseudonymous_message_id"):
                raise _fail("selected_message_mapping_incoherent")
            emitted_messages[message.message_id] = calculated
        messages: list[dict[str, Any]] = []
        for message in conversation.messages:
            pseudonymous_message_id = emitted_messages[message.message_id]
            value: dict[str, Any] = {
                "message_id": pseudonymous_message_id,
                "conversation_id": pseudonymous_conversation_id,
                "role": message.role,
                "content": message.content,
                "position": message.position,
                "parent_id": _branch_reference(
                    message.parent_id,
                    emitted_messages=emitted_messages,
                    pseudonymizer=pseudonymizer,
                    source_conversation_id=source_conversation_id,
                ),
                "child_ids": [
                    _branch_reference(
                        item,
                        emitted_messages=emitted_messages,
                        pseudonymizer=pseudonymizer,
                        source_conversation_id=source_conversation_id,
                    )
                    for item in message.child_ids
                ],
                "content_type": message.content_type,
            }
            if message.created_at is not None:
                value["created_at"] = message.created_at
            if message.updated_at is not None:
                value["updated_at"] = message.updated_at
            messages.append(value)
        resolvable = {
            f"evidence://{pseudonymous_conversation_id}/{item['message_id']}"
            for item in messages
        }
        evidence_refs = candidate.get("evidence_refs")
        if not isinstance(evidence_refs, list) or not set(evidence_refs).issubset(resolvable):
            raise _fail("selected_evidence_ref_not_resolvable")
        record_base = {
            "pseudonymous_conversation_id": pseudonymous_conversation_id,
            "source_class": boundary.SOURCE_CLASS,
            "candidate_id": candidate_id,
            "candidate_hash": candidate["candidate_hash"],
            "selection_scope_id": approval.selection_scope_id,
            "local_analysis_approval_id": approval.approval_id,
            "private_review_receipt_id": receipt.receipt_id,
            "private_review_receipt_hash": receipt.receipt_hash,
            "review_session_id": session.review_session_id,
            "review_ledger_hash": ledger_hash,
            "evidence_refs": evidence_refs,
            "messages": messages,
            "provenance_statement": (
                "Private-validation evidence pseudonymized after explicit review and "
                "local-analysis approval; source identities remain in the restricted mapping."
            ),
        }
        records.append({**record_base, "record_hash": canonical_hash(record_base)})
    return tuple(records)


def _build_frozen_slice(
    *,
    source_pack_hash: str,
    approval: ReviewedSelectionApproval,
    receipt: PrivateReviewApprovalReceipt,
    records: tuple[dict[str, Any], ...],
) -> FrozenEvidenceSlice:
    seed = {
        "source_pack_hash": source_pack_hash,
        "approval_hash": approval.approval_hash,
        "receipt_hash": receipt.receipt_hash,
        "record_hashes": [item["record_hash"] for item in records],
        "materializer_version": MATERIALIZER_VERSION,
    }
    slice_id = "frozen-private-review-" + canonical_hash(seed).removeprefix("sha256:")[:20]
    base = {
        "slice_id": slice_id,
        "version": 1,
        "source_pack_hash": source_pack_hash,
        "adapter_version": parser_v14.ADAPTER_VERSION,
        "redaction_version": MATERIALIZER_VERSION,
        "corpus_approval_id": approval.approval_id,
        "records": list(records),
    }
    return FrozenEvidenceSlice(
        slice_id=slice_id,
        version=1,
        source_pack_hash=source_pack_hash,
        adapter_version=parser_v14.ADAPTER_VERSION,
        redaction_version=MATERIALIZER_VERSION,
        corpus_approval_id=approval.approval_id,
        records=records,
        slice_hash=canonical_hash(base),
    )


def _publish_core(review: Path, contents: dict[str, str]) -> None:
    temporary = review / f".derived.tmp-{secrets.token_hex(8)}"
    published = False
    try:
        temporary.mkdir(mode=0o700)
        for relative, content in sorted(contents.items()):
            target = temporary / Path(relative).name
            _atomic_write(target, content)
        destination = review / "derived"
        if destination.exists() or destination.is_symlink():
            raise _fail("core_artifact_collision")
        os.rename(temporary, destination)
        published = True
    except (OSError, PrivateReviewedCoreError) as error:
        if isinstance(error, PrivateReviewedCoreError):
            raise
        raise _fail("core_publication_failed") from error
    finally:
        if not published and temporary.exists() and not temporary.is_symlink():
            shutil.rmtree(temporary)


def continue_private_reviewed_core(
    *,
    input_directory: Path,
    ranking_run: Path,
    review_directory: Path,
    approved_for_local_analysis: bool,
    approved_at: str,
    segmentation_version: str,
    lane: str | None,
    confirmed: bool,
    environment: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    _require_entry_gate(lane=lane, confirmed=confirmed, environment=environment)
    if not approved_for_local_analysis:
        raise _fail("explicit_local_analysis_approval_required")
    if not approved_at or not segmentation_version:
        raise _fail("approval_time_and_segmentation_version_required")
    source, run = boundary.validate_inspection_paths(input_directory, ranking_run)
    state = _load_review_run(review_directory, run)
    if state.manifest["status"] == "core_complete":
        raise _fail("completed_review_is_immutable")
    if any(
        boundary._is_within(state.path, item) or boundary._is_within(item, state.path)  # noqa: SLF001
        for item in (source, run)
    ):
        raise _fail("input_run_review_relationship_refused")
    selected_ids = _selected_candidate_ids(state.ledger)
    if not selected_ids:
        raise _fail("inspected_classified_selected_candidate_required")
    ranking_manifest, mapping, ranked_candidates = _ranking_binding(run)
    try:
        raw = parser_v14.read_parser_pack_v14(source)
        if raw.source_hash != ranking_manifest.get("pack_fingerprint"):
            raise _fail("pack_fingerprint_mismatch")
        pack = ParserPackV14Normalizer().normalize(raw, source_class=boundary.SOURCE_CLASS)
    except PrivateReviewedCoreError:
        raise
    except (OSError, ValueError, parser_v14.ParserPackV14Error) as error:
        raise _fail("pack_validation_failed") from error
    approval = ReviewedSelectionApproval.create(
        ranking_run_id=state.session.ranking_run_id,
        candidate_artifact_hash=state.session.candidate_artifact_hash,
        approved_candidate_ids=selected_ids,
        approved_at=approved_at,
    )
    receipt = PrivateReviewApprovalReceipt.create(
        session=state.session,
        ledger_hash=state.ledger.ledger_hash,
        approval=approval,
    )
    records = _materialize_selected_records(
        pack=pack,
        ranked_candidates=ranked_candidates,
        mapping=mapping,
        selected_candidate_ids=selected_ids,
        approval=approval,
        receipt=receipt,
        session=state.session,
        ledger_hash=state.ledger.ledger_hash,
    )
    frozen_slice = _build_frozen_slice(
        source_pack_hash=pack.source_hash,
        approval=approval,
        receipt=receipt,
        records=records,
    )
    if not frozen_slice.verify_hash() or not approval.verify_hash() or not receipt.verify_hash():
        raise _fail("core_lineage_hash_mismatch")
    episodes = extract_episodes(frozen_slice, segmentation_version=segmentation_version)
    occurrences = normalize_episodes(episodes)
    core_contents = {
        RECEIPT_FILE: pretty_json(receipt.to_dict()),
        APPROVAL_FILE: pretty_json(approval.to_dict()),
        SLICE_FILE: pretty_json(frozen_slice.to_dict()),
        EPISODES_FILE: _jsonl(episodes),
        OCCURRENCES_FILE: _jsonl(occurrences),
    }
    session_content = (state.path / SESSION_FILE).read_text(encoding="utf-8")
    ledger_content = (state.path / LEDGER_FILE).read_text(encoding="utf-8")
    all_artifacts = {
        SESSION_FILE: session_content,
        LEDGER_FILE: ledger_content,
        **core_contents,
    }
    core_lineage = {
        "selection_scope_id": approval.selection_scope_id,
        "approved_candidate_ids": list(selected_ids),
        "approval_id": approval.approval_id,
        "approval_hash": approval.approval_hash,
        "receipt_id": receipt.receipt_id,
        "receipt_hash": receipt.receipt_hash,
        "frozen_slice_id": frozen_slice.slice_id,
        "frozen_slice_hash": frozen_slice.slice_hash,
        "episode_ids": [item.episode_id for item in episodes],
        "episode_input_hashes": [item.input_hash for item in episodes],
        "occurrence_ids": [item.occurrence_id for item in occurrences],
        "occurrence_input_hashes": [item.input_hash for item in occurrences],
    }
    manifest_content = _render_manifest(
        status="core_complete",
        session=state.session,
        ledger=state.ledger,
        artifact_contents=all_artifacts,
        core_lineage=core_lineage,
    )
    _publish_core(state.path, core_contents)
    _atomic_write(state.path / MANIFEST_FILE, manifest_content)
    return {
        "operation": "continue_private_reviewed_core",
        "status": "core_complete",
        "selected_candidate_count": len(selected_ids),
        "frozen_record_count": len(records),
        "episode_count": len(episodes),
        "occurrence_count": len(occurrences),
        "review_ledger_hash": state.ledger.ledger_hash,
        "lineage_hash": canonical_hash(core_lineage),
        "provider_call_performed": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    prepare = subparsers.add_parser("prepare")
    prepare.add_argument("--lane", required=True)
    prepare.add_argument("--confirm-private-validation", action="store_true")
    prepare.add_argument("--ranking-run", type=Path, required=True)
    prepare.add_argument("--output", type=Path, required=True)
    prepare.add_argument("--created-at", required=True)
    record = subparsers.add_parser("record-event")
    record.add_argument("--lane", required=True)
    record.add_argument("--confirm-private-validation", action="store_true")
    record.add_argument("--ranking-run", type=Path, required=True)
    record.add_argument("--review-dir", type=Path, required=True)
    record.add_argument("--candidate-id", required=True)
    record.add_argument("--action", choices=("inspect", "classify", "select", "reject", "reopen"), required=True)
    record.add_argument("--classification")
    record.add_argument("--recorded-at", required=True)
    record.add_argument("--human-rationale")
    proceed = subparsers.add_parser("continue")
    proceed.add_argument("--lane", required=True)
    proceed.add_argument("--confirm-private-validation", action="store_true")
    proceed.add_argument("--input", type=Path, required=True)
    proceed.add_argument("--ranking-run", type=Path, required=True)
    proceed.add_argument("--review-dir", type=Path, required=True)
    proceed.add_argument("--approved-for-local-analysis", action="store_true")
    proceed.add_argument("--approved-at", required=True)
    proceed.add_argument("--segmentation-version", default="1.0.0")
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            report = prepare_private_reviewed_core(
                ranking_run=args.ranking_run,
                output_directory=args.output,
                created_at=args.created_at,
                lane=args.lane,
                confirmed=args.confirm_private_validation,
            )
        elif args.command == "record-event":
            report = record_private_review_event(
                ranking_run=args.ranking_run,
                review_directory=args.review_dir,
                candidate_id=args.candidate_id,
                action=args.action,
                classification=args.classification,
                recorded_at=args.recorded_at,
                human_rationale=args.human_rationale,
                lane=args.lane,
                confirmed=args.confirm_private_validation,
            )
        else:
            report = continue_private_reviewed_core(
                input_directory=args.input,
                ranking_run=args.ranking_run,
                review_directory=args.review_dir,
                approved_for_local_analysis=args.approved_for_local_analysis,
                approved_at=args.approved_at,
                segmentation_version=args.segmentation_version,
                lane=args.lane,
                confirmed=args.confirm_private_validation,
            )
    except (PrivateReviewedCoreError, boundary.PrivateValidationBoundaryError, ValueError) as error:
        parser.error(str(error))
    print(canonical_json(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
