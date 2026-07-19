"""Resumable public review-to-Core slice over a synthetic Parser V1.4 pack.

The three commands deliberately separate deterministic discovery, explicit
human review events, and a distinct local-analysis approval.  The slice stops
after ComparableOccurrence and never reads the historical downstream fixtures.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from conversation_pattern_forge.adapters.parser_pack_v14 import (
    ADAPTER_VERSION,
    PACK_SCHEMA,
    ParserPackV14Error,
    read_parser_pack_v14,
)
from conversation_pattern_forge.adapters.parser_pack_v14_normalizer import (
    NORMALIZER_VERSION,
    ParserPackV14Normalizer,
)
from conversation_pattern_forge.atlas.candidates import ConversationCandidate
from conversation_pattern_forge.atlas.clusters import CandidateCluster
from conversation_pattern_forge.atlas.signals import ExtractedSignals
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
from conversation_pattern_forge.discovery.discovery_request import DiscoveryRequest
from conversation_pattern_forge.discovery.review_bridge import (
    BRIDGE_VERSION,
    ReviewApprovalReceipt,
    approve_selected_candidates,
    freeze_approved_synthetic_candidates,
)
from conversation_pattern_forge.discovery.scan_run import ScanRun
from conversation_pattern_forge.discovery.scan_spec import ScanSpec
from conversation_pattern_forge.privacy.frozen_slice import FrozenEvidenceSlice
from conversation_pattern_forge.privacy.sharing_policy import safe_demo_mode_enabled
from conversation_pattern_forge.public_vertical_slice import (
    PUBLIC_LANE,
    PublicVerticalSliceResult,
    rendered_outputs,
)
from conversation_pattern_forge.review.candidate_review import (
    CandidateReviewLedger,
    EffectiveCandidateState,
    ReviewSession,
)
from conversation_pattern_forge.review.markdown_projection import (
    MARKDOWN_PROJECTION_VERSION,
    render_candidate_review_markdown,
)
from conversation_pattern_forge.review.note_locator import (
    CandidateNoteLink,
    ParserNoteLocationError,
)
from conversation_pattern_forge.review_preview import (
    DEFAULT_TOP_K,
    PREVIEW_FILENAME,
    PREVIEW_VERSION,
    PublicReviewPreviewError,
    build_public_review_preview,
    validate_preview_paths,
)
from conversation_pattern_forge.serialization import (
    canonical_hash,
    canonical_json,
    pretty_json,
)


SLICE_VERSION = "public-reviewed-core-slice/1.0.0"
RUN_FILENAME = "reviewed_core_run.json"
SESSION_FILENAME = "review_session.json"
LEDGER_FILENAME = "review_ledger.json"
NOTE_LINKS_FILENAME = "candidate_note_links.jsonl"
RECEIPTS_FILENAME = "review_approval_receipts.jsonl"
APPROVALS_FILENAME = "corpus_approvals.jsonl"
SLICES_FILENAME = "frozen_evidence_slices.jsonl"
EPISODES_FILENAME = "episodes.jsonl"
OCCURRENCES_FILENAME = "comparable_occurrences.jsonl"

SCAN_FILES = frozenset(
    {
        "discovery_request.json",
        "scan_spec.json",
        "scan_run.json",
        "lexical_index.json",
        "conversation_candidates.jsonl",
        "candidate_clusters.jsonl",
        "drill_down_states.jsonl",
        "run_summary.json",
    }
)
PREPARED_FILES = frozenset(
    {
        *SCAN_FILES,
        PREVIEW_FILENAME,
        SESSION_FILENAME,
        LEDGER_FILENAME,
        NOTE_LINKS_FILENAME,
        RUN_FILENAME,
    }
)
CORE_FILES = frozenset(
    {
        RECEIPTS_FILENAME,
        APPROVALS_FILENAME,
        SLICES_FILENAME,
        EPISODES_FILENAME,
        OCCURRENCES_FILENAME,
    }
)


class PublicReviewedCoreSliceError(ValueError):
    """Fail-closed error that never includes a payload or absolute path."""


def _fail(code: str) -> PublicReviewedCoreSliceError:
    return PublicReviewedCoreSliceError(f"public_reviewed_core_slice:{code}")


def _require_public_mode(lane: str) -> None:
    if lane != PUBLIC_LANE:
        raise _fail("public_fixture_lane_required")
    if not safe_demo_mode_enabled():
        raise _fail("safe_demo_mode_required")


def _file_hash(content: str) -> str:
    return "sha256:" + hashlib.sha256(content.encode("utf-8")).hexdigest()


def _jsonl(values: tuple[Any, ...]) -> str:
    return "".join(canonical_json(value.to_dict()) + "\n" for value in values)


def _regular_file(path: Path) -> None:
    try:
        mode = path.lstat().st_mode
    except OSError as error:
        raise _fail("run_artifact_missing") from error
    if path.is_symlink() or not stat.S_ISREG(mode):
        raise _fail("run_artifact_plain_file_required")


def _existing_run_directory(run_directory: Path, repository_root: Path) -> Path:
    raw = Path(run_directory)
    if not raw.is_absolute() or ".." in raw.parts:
        raise _fail("run_directory_absolute_path_required")
    for candidate in (raw, *raw.parents):
        if candidate.exists() and candidate.is_symlink():
            raise _fail("run_directory_symlink_refused")
    try:
        run = raw.resolve(strict=True)
        mode = run.lstat().st_mode
        repository = repository_root.resolve(strict=True)
    except OSError as error:
        raise _fail("run_directory_plain_directory_required") from error
    if not stat.S_ISDIR(mode):
        raise _fail("run_directory_plain_directory_required")
    if run == repository or run.is_relative_to(repository):
        raise _fail("run_directory_repository_path_refused")
    return run


def _atomic_write(path: Path, content: str) -> None:
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.tmp-", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content.encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        if path.is_symlink():
            raise _fail("run_artifact_symlink_refused")
        os.replace(temporary, path)
        os.chmod(path, 0o600)
    except Exception:
        if temporary.exists() and not temporary.is_symlink():
            temporary.unlink()
        raise


def _write_new_run(output: Path, contents: dict[str, str]) -> None:
    temporary = Path(tempfile.mkdtemp(prefix=f".{output.name}.tmp-", dir=output.parent))
    published = False
    try:
        os.chmod(temporary, 0o700)
        for name, content in sorted(contents.items()):
            target = temporary / name
            descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(content.encode("utf-8"))
                handle.flush()
                os.fsync(handle.fileno())
        if output.exists() or output.is_symlink():
            raise _fail("output_collision")
        os.rename(temporary, output)
        published = True
    except PublicReviewedCoreSliceError:
        raise
    except OSError as error:
        raise _fail("publication_failed") from error
    finally:
        if not published and temporary.exists() and not temporary.is_symlink():
            shutil.rmtree(temporary)


def _read_json(path: Path) -> dict[str, Any]:
    _regular_file(path)
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise _fail("run_artifact_invalid_json") from error
    if not isinstance(value, dict):
        raise _fail("run_artifact_json_object_required")
    return value


def _read_jsonl(path: Path) -> tuple[dict[str, Any], ...]:
    _regular_file(path)
    try:
        values = tuple(
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    except (OSError, json.JSONDecodeError) as error:
        raise _fail("run_artifact_invalid_jsonl") from error
    if any(not isinstance(value, dict) for value in values):
        raise _fail("run_artifact_jsonl_object_required")
    return values


def _signals(value: dict[str, Any]) -> ExtractedSignals:
    expected = {
        "human_intent_refs",
        "expected_result_refs",
        "work_gestures",
        "artifact_refs",
        "tool_refs",
        "assistant_corroboration_refs",
        "theme_refs",
        "unmapped_refs",
        "workflow_signal",
        "extractor_version",
    }
    if set(value) != expected:
        raise _fail("candidate_signals_invalid")
    return ExtractedSignals(
        human_intent_refs=tuple(value["human_intent_refs"]),
        expected_result_refs=tuple(value["expected_result_refs"]),
        work_gestures={
            key: tuple(refs) for key, refs in value["work_gestures"].items()
        },
        artifact_refs=tuple(value["artifact_refs"]),
        tool_refs=tuple(value["tool_refs"]),
        assistant_corroboration_refs=tuple(value["assistant_corroboration_refs"]),
        theme_refs=tuple(value["theme_refs"]),
        unmapped_refs=tuple(value["unmapped_refs"]),
        workflow_signal=value["workflow_signal"],
    )


def _candidate(value: dict[str, Any]) -> ConversationCandidate:
    return ConversationCandidate(
        candidate_id=value["candidate_id"],
        pseudonymous_conversation_id=value["pseudonymous_conversation_id"],
        score=value["score"],
        signals=_signals(value["signals"]),
        reasons=tuple(value["reasons"]),
        evidence_refs=tuple(value["evidence_refs"]),
        context_status=value["context_status"],
        candidate_hash=value["candidate_hash"],
        corpus_conversation_id=value.get("corpus_conversation_id"),
        identity_kind=value.get("identity_kind"),
    )


def _cluster(value: dict[str, Any]) -> CandidateCluster:
    return CandidateCluster(
        cluster_id=value["cluster_id"],
        candidate_ids=tuple(value["candidate_ids"]),
        shared_signals=tuple(value["shared_signals"]),
        score=value["score"],
        cluster_policy_version=value["cluster_policy_version"],
        pattern_claimed=value["pattern_claimed"],
        cluster_hash=value["cluster_hash"],
    )


@dataclass(frozen=True, slots=True)
class PreparedReviewRun:
    request: DiscoveryRequest
    scan_spec: ScanSpec
    scan_run: ScanRun
    lexical_index: dict[str, Any]
    candidates: tuple[ConversationCandidate, ...]
    clusters: tuple[CandidateCluster, ...]
    drill_down_states: tuple[dict[str, Any], ...]
    session: ReviewSession
    ledger: CandidateReviewLedger
    note_links: tuple[CandidateNoteLink, ...]
    manifest: dict[str, Any]


def _manifest_payload(
    *,
    status: str,
    scan_run: ScanRun,
    session: ReviewSession,
    ledger: CandidateReviewLedger,
    artifact_contents: dict[str, str],
    top_k: int,
    core_lineage: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = {
        "contract_version": SLICE_VERSION,
        "status": status,
        "scan_run_id": scan_run.scan_run_id,
        "scan_result_hash": scan_run.result_hash,
        "review_session_id": session.review_session_id,
        "review_ledger_hash": ledger.ledger_hash,
        "top_k": top_k,
        "artifact_hashes": {
            name: _file_hash(content)
            for name, content in sorted(artifact_contents.items())
        },
        "versions": {
            "adapter": scan_run.adapter_version,
            "normalizer": scan_run.versions.get("normalizer", "not_applicable"),
            "scan": scan_run.versions["slice"],
            "review_preview": PREVIEW_VERSION,
            "markdown_projection": MARKDOWN_PROJECTION_VERSION,
            "review_bridge": BRIDGE_VERSION,
            "episode_extractor": EPISODE_EXTRACTOR_VERSION,
            "occurrence_normalizer": NORMALIZATION_VERSION,
        },
        "lineage": {
            "discovery_request_id": session.discovery_request_id,
            "scan_spec_id": scan_run.scan_spec_id,
            "scan_run_id": scan_run.scan_run_id,
            "candidate_ids": list(session.ordered_candidate_ids),
            "review_session_id": session.review_session_id,
            "review_ledger_hash": ledger.ledger_hash,
            **(core_lineage or {}),
        },
        "safe_demo_mode": True,
        "provider_call_performed": False,
    }
    return {**payload, "run_hash": canonical_hash(payload)}


def _render_manifest(**kwargs: Any) -> str:
    return pretty_json(_manifest_payload(**kwargs))


def _verify_manifest(
    run: Path,
    manifest: dict[str, Any],
    *,
    expected_artifacts: frozenset[str],
) -> None:
    if manifest.get("contract_version") != SLICE_VERSION:
        raise _fail("run_contract_version_mismatch")
    run_hash = manifest.get("run_hash")
    payload = {key: value for key, value in manifest.items() if key != "run_hash"}
    if run_hash != canonical_hash(payload):
        raise _fail("run_manifest_hash_mismatch")
    artifact_hashes = manifest.get("artifact_hashes")
    if not isinstance(artifact_hashes, dict):
        raise _fail("run_manifest_artifact_hashes_required")
    if frozenset(artifact_hashes) != expected_artifacts:
        raise _fail("run_manifest_artifact_set_mismatch")
    for name, expected in artifact_hashes.items():
        path = run / name
        _regular_file(path)
        if _file_hash(path.read_text(encoding="utf-8")) != expected:
            raise _fail("run_artifact_hash_mismatch")


def _load_prepared_run(run: Path) -> PreparedReviewRun:
    manifest = _read_json(run / RUN_FILENAME)
    status = manifest.get("status")
    if status not in {"review_pending", "review_in_progress", "core_complete"}:
        raise _fail("run_status_invalid")
    expected = PREPARED_FILES | (CORE_FILES if status == "core_complete" else frozenset())
    actual = frozenset(path.name for path in run.iterdir())
    if actual != expected or any(path.is_dir() for path in run.iterdir()):
        raise _fail("run_artifact_set_mismatch")
    _verify_manifest(
        run,
        manifest,
        expected_artifacts=expected - {RUN_FILENAME},
    )

    request_value = _read_json(run / "discovery_request.json")
    spec_value = _read_json(run / "scan_spec.json")
    scan_value = _read_json(run / "scan_run.json")
    lexical_value = _read_json(run / "lexical_index.json")
    candidate_values = _read_jsonl(run / "conversation_candidates.jsonl")
    cluster_values = _read_jsonl(run / "candidate_clusters.jsonl")
    drill_values = _read_jsonl(run / "drill_down_states.jsonl")
    request = DiscoveryRequest.from_dict(request_value)
    spec = ScanSpec.from_dict(spec_value)
    scan_run = ScanRun.from_dict(scan_value)
    candidates = tuple(_candidate(value) for value in candidate_values)
    clusters = tuple(_cluster(value) for value in cluster_values)
    session = ReviewSession.from_dict(_read_json(run / SESSION_FILENAME))
    ledger = CandidateReviewLedger.from_dict(_read_json(run / LEDGER_FILENAME))
    links = tuple(CandidateNoteLink(**value) for value in _read_jsonl(run / NOTE_LINKS_FILENAME))

    result_payload = {
        "request": request_value,
        "scan_spec": spec_value,
        "lexical_index": lexical_value,
        "candidates": list(candidate_values),
        "clusters": list(cluster_values),
        "drill_down_states": list(drill_values),
    }
    if canonical_hash(result_payload) != scan_run.result_hash:
        raise _fail("scan_result_hash_mismatch")
    if canonical_hash(list(candidate_values)) != scan_run.hashes.get("candidates"):
        raise _fail("candidate_collection_hash_mismatch")
    if canonical_hash(list(cluster_values)) != scan_run.hashes.get("clusters"):
        raise _fail("cluster_collection_hash_mismatch")
    if tuple(item.candidate_id for item in candidates) != scan_run.candidate_ids:
        raise _fail("candidate_order_mismatch")
    if tuple(item.cluster_id for item in clusters) != scan_run.cluster_ids:
        raise _fail("cluster_order_mismatch")
    if ledger.session != session:
        raise _fail("review_ledger_session_mismatch")
    if (
        session.scan_run_id != scan_run.scan_run_id
        or session.scan_result_hash != scan_run.result_hash
        or session.discovery_request_id != request.request_id
    ):
        raise _fail("review_session_scan_lineage_mismatch")
    top_k = manifest.get("top_k")
    if session.ordered_candidate_ids != tuple(scan_run.candidate_ids[:top_k]):
        raise _fail("review_candidate_order_mismatch")
    if {link.candidate_id for link in links} != set(session.ordered_candidate_ids):
        raise _fail("candidate_note_link_set_mismatch")
    if manifest.get("review_ledger_hash") != ledger.ledger_hash:
        raise _fail("run_ledger_hash_mismatch")
    return PreparedReviewRun(
        request=request,
        scan_spec=spec,
        scan_run=scan_run,
        lexical_index=lexical_value,
        candidates=candidates,
        clusters=clusters,
        drill_down_states=drill_values,
        session=session,
        ledger=ledger,
        note_links=links,
        manifest=manifest,
    )


def _drill_down_statuses(state: PreparedReviewRun) -> dict[str, str]:
    required = set(state.session.ordered_candidate_ids)
    statuses: dict[str, str] = {}
    for item in state.drill_down_states:
        if (
            item.get("status") != "inspection_required"
            or item.get("inspected_candidate_ids")
            or item.get("selected_candidate_id") is not None
        ):
            raise _fail("atlas_drill_down_state_mutated")
        for candidate_id in item.get("ordered_candidate_ids", []):
            if candidate_id in required:
                if candidate_id in statuses:
                    raise _fail("atlas_drill_down_candidate_ambiguous")
                statuses[candidate_id] = "inspection_required"
    if set(statuses) != required:
        raise _fail("atlas_drill_down_candidate_unresolved")
    return statuses


def _review_candidates(state: PreparedReviewRun) -> tuple[ConversationCandidate, ...]:
    by_id = {candidate.candidate_id: candidate for candidate in state.candidates}
    try:
        return tuple(by_id[candidate_id] for candidate_id in state.session.ordered_candidate_ids)
    except KeyError as error:
        raise _fail("review_candidate_unresolved") from error


def _render_current_preview(state: PreparedReviewRun, ledger: CandidateReviewLedger) -> str:
    return render_candidate_review_markdown(
        state.session,
        _review_candidates(state),
        ledger.effective_states(),
        state.note_links,
        ledger_hash=ledger.ledger_hash,
        display_question=state.request.human_request,
        drill_down_statuses=_drill_down_statuses(state),
    )


def prepare_reviewed_core_run(
    *,
    input_directory: Path,
    output_directory: Path,
    question: str,
    top_k: int = DEFAULT_TOP_K,
    repository_root: Path,
    lane: str = PUBLIC_LANE,
) -> dict[str, Any]:
    """Run discovery once and atomically publish an empty review session."""
    _require_public_mode(lane)
    source, output = validate_preview_paths(
        input_directory, output_directory, repository_root=repository_root
    )
    try:
        result = build_public_review_preview(
            source,
            question,
            top_k=top_k,
            repository_root=repository_root,
        )
    except (ParserPackV14Error, ParserNoteLocationError, PublicReviewPreviewError) as error:
        raise _fail("prepare_failed") from error
    contents = rendered_outputs(result.scan)
    contents.update(
        {
            PREVIEW_FILENAME: result.markdown,
            SESSION_FILENAME: pretty_json(result.session.to_dict()),
            LEDGER_FILENAME: pretty_json(result.ledger.to_dict()),
            NOTE_LINKS_FILENAME: _jsonl(result.note_links),
        }
    )
    contents[RUN_FILENAME] = _render_manifest(
        status="review_pending",
        scan_run=result.scan.scan_run,
        session=result.session,
        ledger=result.ledger,
        artifact_contents=contents,
        top_k=top_k,
    )
    if frozenset(contents) != PREPARED_FILES:
        raise _fail("prepare_artifact_contract_mismatch")
    _write_new_run(output, contents)
    return {
        "operation": "prepare",
        "status": "review_pending",
        "scan_run_id": result.scan.scan_run.scan_run_id,
        "review_session_id": result.session.review_session_id,
        "candidate_count": len(result.candidates),
        "ledger_hash": result.ledger.ledger_hash,
        "human_actions_inferred": False,
        "provider_call_performed": False,
    }


def record_review_event(
    *,
    run_directory: Path,
    candidate_id: str,
    action: str,
    recorded_at: str,
    repository_root: Path,
    lane: str = PUBLIC_LANE,
    classification: str | None = None,
    human_rationale: str | None = None,
) -> dict[str, Any]:
    """Append one explicit human event and refresh only derived review state."""
    _require_public_mode(lane)
    run = _existing_run_directory(run_directory, repository_root)
    state = _load_prepared_run(run)
    if state.manifest["status"] == "core_complete":
        raise _fail("completed_core_run_is_immutable")
    ledger = state.ledger.append(
        candidate_id=candidate_id,
        action=action,
        classification=classification,
        recorded_at=recorded_at,
        human_rationale=human_rationale,
    )
    preview = _render_current_preview(state, ledger)
    ledger_content = pretty_json(ledger.to_dict())
    current = {
        name: (run / name).read_text(encoding="utf-8")
        for name in sorted(PREPARED_FILES - {RUN_FILENAME, LEDGER_FILENAME, PREVIEW_FILENAME})
    }
    current[LEDGER_FILENAME] = ledger_content
    current[PREVIEW_FILENAME] = preview
    manifest = _render_manifest(
        status="review_in_progress",
        scan_run=state.scan_run,
        session=state.session,
        ledger=ledger,
        artifact_contents=current,
        top_k=state.manifest["top_k"],
    )
    _atomic_write(run / LEDGER_FILENAME, ledger_content)
    _atomic_write(run / PREVIEW_FILENAME, preview)
    _atomic_write(run / RUN_FILENAME, manifest)
    effective = next(
        item for item in ledger.effective_states() if item.candidate_id == candidate_id
    )
    return {
        "operation": "record_event",
        "status": "recorded",
        "event_count": len(ledger.events),
        "ledger_hash": ledger.ledger_hash,
        "candidate_id": candidate_id,
        "effective_state": effective.state.value,
        "approval_created": False,
        "provider_call_performed": False,
    }


def _core_lineage(
    receipts: tuple[ReviewApprovalReceipt, ...],
    slices: tuple[FrozenEvidenceSlice, ...],
    episodes: tuple[Episode, ...],
    occurrences: tuple[ComparableOccurrence, ...],
) -> dict[str, Any]:
    return {
        "review_approval_receipt_ids": [item.receipt_id for item in receipts],
        "review_approval_receipt_hashes": [item.receipt_hash for item in receipts],
        "corpus_approval_ids": [item.corpus_approval.approval_id for item in receipts],
        "corpus_approval_hashes": [item.corpus_approval.approval_hash for item in receipts],
        "frozen_slice_ids": [item.slice_id for item in slices],
        "frozen_slice_hashes": [item.slice_hash for item in slices],
        "episode_ids": [item.episode_id for item in episodes],
        "episode_input_hashes": [item.input_hash for item in episodes],
        "occurrence_ids": [item.occurrence_id for item in occurrences],
        "occurrence_input_hashes": [item.input_hash for item in occurrences],
    }


def continue_reviewed_core_run(
    *,
    input_directory: Path,
    run_directory: Path,
    approved_for_local_analysis: bool,
    approved_at: str,
    segmentation_version: str,
    repository_root: Path,
    lane: str = PUBLIC_LANE,
) -> dict[str, Any]:
    """Approve reviewed candidates, freeze current evidence, and stop at occurrences."""
    _require_public_mode(lane)
    if not approved_for_local_analysis:
        raise _fail("explicit_local_analysis_approval_required")
    if not approved_at or not segmentation_version:
        raise _fail("explicit_approval_time_and_segmentation_version_required")
    run = _existing_run_directory(run_directory, repository_root)
    state = _load_prepared_run(run)
    if state.manifest["status"] == "core_complete":
        raise _fail("completed_core_run_is_immutable")
    states = state.ledger.effective_states()
    selected = tuple(
        item for item in states if item.state is EffectiveCandidateState.SELECTED
    )
    if not selected:
        raise _fail("inspected_classified_selected_candidate_required")

    source = Path(input_directory)
    if not source.is_absolute() or source.is_symlink():
        raise _fail("input_plain_absolute_directory_required")
    try:
        source = source.resolve(strict=True)
    except OSError as error:
        raise _fail("input_plain_absolute_directory_required") from error
    if (
        not source.is_dir()
        or run == source
        or run.is_relative_to(source)
        or source.is_relative_to(run)
    ):
        raise _fail("input_run_relationship_refused")
    raw_pack = read_parser_pack_v14(source)
    pack = ParserPackV14Normalizer().normalize(raw_pack, source_class="synthetic")
    if (
        pack.pack_schema != PACK_SCHEMA
        or pack.pack_id != state.scan_run.pack_id
        or pack.source_hash != state.scan_run.input_hash
        or pack.content_hash != state.scan_run.hashes.get("corpus")
    ):
        raise _fail("input_pack_does_not_match_prepared_scan")

    permissions = ApprovalPermissions(approved_for_local_analysis=True)
    receipts = approve_selected_candidates(
        state.ledger,
        state.clusters,
        permissions=permissions,
        approved_at=approved_at,
    )
    clusters_by_id = {cluster.cluster_id: cluster for cluster in state.clusters}
    slices = tuple(
        freeze_approved_synthetic_candidates(
            pack,
            state.candidates,
            clusters_by_id[receipt.corpus_approval.candidate_cluster_id],
            receipt,
            adapter_version=state.scan_run.adapter_version,
        )
        for receipt in receipts
    )
    if any(not item.verify_hash() for item in slices):
        raise _fail("frozen_slice_hash_mismatch")
    episodes = tuple(
        sorted(
            (
                episode
                for frozen_slice in slices
                for episode in extract_episodes(
                    frozen_slice,
                    segmentation_version=segmentation_version,
                )
            ),
            key=lambda item: item.episode_id,
        )
    )
    occurrences = normalize_episodes(episodes)
    core_contents = {
        RECEIPTS_FILENAME: _jsonl(receipts),
        APPROVALS_FILENAME: "".join(
            canonical_json(item.corpus_approval.to_dict()) + "\n" for item in receipts
        ),
        SLICES_FILENAME: _jsonl(slices),
        EPISODES_FILENAME: _jsonl(episodes),
        OCCURRENCES_FILENAME: _jsonl(occurrences),
    }
    existing = {
        name: (run / name).read_text(encoding="utf-8")
        for name in sorted(PREPARED_FILES - {RUN_FILENAME})
    }
    all_artifacts = {**existing, **core_contents}
    manifest = _render_manifest(
        status="core_complete",
        scan_run=state.scan_run,
        session=state.session,
        ledger=state.ledger,
        artifact_contents=all_artifacts,
        top_k=state.manifest["top_k"],
        core_lineage=_core_lineage(receipts, slices, episodes, occurrences),
    )
    for name, content in sorted(core_contents.items()):
        if (run / name).exists() or (run / name).is_symlink():
            raise _fail("core_artifact_collision")
        _atomic_write(run / name, content)
    _atomic_write(run / RUN_FILENAME, manifest)
    return {
        "operation": "continue",
        "status": "core_complete",
        "selected_candidate_count": len(selected),
        "approval_count": len(receipts),
        "frozen_slice_count": len(slices),
        "episode_count": len(episodes),
        "occurrence_count": len(occurrences),
        "review_ledger_hash": state.ledger.ledger_hash,
        "lineage_hash": canonical_hash(
            _core_lineage(receipts, slices, episodes, occurrences)
        ),
        "provider_call_performed": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    prepare = subparsers.add_parser("prepare")
    prepare.add_argument("--lane", required=True)
    prepare.add_argument("--input", type=Path, required=True)
    prepare.add_argument("--question", required=True)
    prepare.add_argument("--output", type=Path, required=True)
    prepare.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)

    record = subparsers.add_parser("record-event")
    record.add_argument("--lane", required=True)
    record.add_argument("--run-dir", type=Path, required=True)
    record.add_argument("--candidate-id", required=True)
    record.add_argument(
        "--action",
        choices=("inspect", "classify", "select", "reject", "reopen"),
        required=True,
    )
    record.add_argument("--classification")
    record.add_argument("--recorded-at", required=True)
    record.add_argument("--human-rationale")

    proceed = subparsers.add_parser("continue")
    proceed.add_argument("--lane", required=True)
    proceed.add_argument("--input", type=Path, required=True)
    proceed.add_argument("--run-dir", type=Path, required=True)
    proceed.add_argument("--approved-for-local-analysis", action="store_true")
    proceed.add_argument("--approved-at", required=True)
    proceed.add_argument("--segmentation-version", default="1.0.0")

    args = parser.parse_args(argv)
    repository_root = Path(__file__).resolve().parents[2]
    try:
        if args.command == "prepare":
            report = prepare_reviewed_core_run(
                input_directory=args.input,
                output_directory=args.output,
                question=args.question,
                top_k=args.top_k,
                repository_root=repository_root,
                lane=args.lane,
            )
        elif args.command == "record-event":
            report = record_review_event(
                run_directory=args.run_dir,
                candidate_id=args.candidate_id,
                action=args.action,
                classification=args.classification,
                recorded_at=args.recorded_at,
                human_rationale=args.human_rationale,
                repository_root=repository_root,
                lane=args.lane,
            )
        else:
            report = continue_reviewed_core_run(
                input_directory=args.input,
                run_directory=args.run_dir,
                approved_for_local_analysis=args.approved_for_local_analysis,
                approved_at=args.approved_at,
                segmentation_version=args.segmentation_version,
                repository_root=repository_root,
                lane=args.lane,
            )
    except (
        ParserPackV14Error,
        ParserNoteLocationError,
        PublicReviewedCoreSliceError,
        ValueError,
    ) as error:
        parser.error(str(error))
    print(canonical_json(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
