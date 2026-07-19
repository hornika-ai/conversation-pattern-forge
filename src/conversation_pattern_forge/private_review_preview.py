"""Project one verified private-validation ranking into a review preview.

The projection is deliberately calculation-free: it consumes the existing
private run artifacts and cannot compile, score, or rank a question.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import conversation_pattern_forge.adapters.parser_pack_v14 as parser_v14
import conversation_pattern_forge.private_validation_boundary as boundary
from conversation_pattern_forge.privacy.run_pseudonymization import (
    PrivateRunPseudonymizer,
    PseudonymizationError,
)
from conversation_pattern_forge.privacy.sharing_policy import safe_demo_mode_enabled
from conversation_pattern_forge.review.markdown_projection import (
    DISPLAY_CONTEXT_MAX_CHARS,
    RankedReviewPreviewRow,
    ReviewPreviewProjection,
    render_ranked_review_preview_markdown,
)
from conversation_pattern_forge.review.note_locator import (
    CandidateNoteLink,
    ParserConversationNoteLocator,
    ParserNoteLocationError,
)
from conversation_pattern_forge.serialization import canonical_hash, canonical_json


PRIVATE_PREVIEW_VERSION = "private-ranking-review-preview/1.0.0"
PREVIEW_FILENAME = "candidate-review-preview.md"
EXPECTED_PREVIEW_FILES = frozenset({PREVIEW_FILENAME})


class PrivateReviewPreviewError(RuntimeError):
    """Console-safe projection failure containing no private values or paths."""


def _fail(code: str) -> PrivateReviewPreviewError:
    return PrivateReviewPreviewError(f"private_review_preview:{code}")


def _validate_display_question(question: str) -> str:
    if not isinstance(question, str) or not question.strip():
        raise _fail("non_empty_display_question_required")
    normalized = question.strip()
    if len(normalized) > DISPLAY_CONTEXT_MAX_CHARS:
        raise _fail("display_question_too_long")
    if any(ord(character) < 32 or ord(character) == 127 for character in normalized):
        raise _fail("display_question_control_characters_refused")
    return normalized


def validate_private_preview_paths(
    input_directory: Path,
    run_directory: Path,
    output_directory: Path,
) -> tuple[Path, Path, Path]:
    """Require three distinct, external, non-overlapping plain directories."""
    source, run = boundary.validate_inspection_paths(input_directory, run_directory)
    output = boundary._validate_external_new_output(  # noqa: SLF001 - shared boundary guard
        output_directory,
        root=boundary.repository_root().resolve(),
    )
    for existing in (source, run):
        if boundary._is_within(output, existing) or boundary._is_within(existing, output):
            raise _fail("input_run_output_relationship_refused")
    return source, run, output


def _run_hashes(run: Path) -> dict[str, str]:
    return {
        relative: boundary._sha256_file(run / relative)  # noqa: SLF001
        for relative in sorted(boundary.EXPECTED_RUN_FILES)
    }


def _load_verified_ranking(
    run: Path,
) -> tuple[
    dict[str, Any],
    dict[str, Any],
    dict[str, Any],
    dict[str, Any],
    tuple[dict[str, Any], ...],
    boundary.PrivateRunHygieneWarnings,
]:
    verification = boundary._verify_private_run(run)  # noqa: SLF001
    manifest = verification.manifest
    mapping = verification.mapping
    loaded_candidates = verification.candidates
    summary = boundary._load_json(run / boundary.DERIVED_SUMMARY)  # noqa: SLF001
    drill_down = boundary._load_json(run / boundary.DERIVED_DRILL_DOWN)  # noqa: SLF001
    candidates = tuple(loaded_candidates)

    candidate_keys = {
        "candidate_id",
        "pseudonymous_conversation_id",
        "identity_kind",
        "score",
        "signals",
        "reasons",
        "evidence_refs",
        "context_status",
        "candidate_hash",
    }
    candidate_ids: list[str] = []
    for candidate in candidates:
        if set(candidate) != candidate_keys:
            raise _fail("candidate_record_shape_invalid")
        candidate_id = candidate.get("candidate_id")
        pseudonymous_conversation_id = candidate.get("pseudonymous_conversation_id")
        reasons = candidate.get("reasons")
        evidence_refs = candidate.get("evidence_refs")
        score = candidate.get("score")
        signals = candidate.get("signals")
        context_status = candidate.get("context_status")
        if (
            not isinstance(candidate_id, str)
            or not candidate_id.startswith("pcandidate-")
            or not isinstance(pseudonymous_conversation_id, str)
            or not pseudonymous_conversation_id.startswith("pconv-")
            or candidate.get("identity_kind") != "run_scoped_hmac_sha256_pseudonym"
            or isinstance(score, bool)
            or not isinstance(score, (int, float))
            or not isinstance(signals, dict)
            or not isinstance(context_status, str)
            or not context_status
            or not isinstance(reasons, list)
            or any(not isinstance(reason, str) or not reason for reason in reasons)
            or not isinstance(evidence_refs, list)
            or not evidence_refs
            or any(
                not isinstance(ref, str) or not ref.startswith("evidence://pconv-")
                for ref in evidence_refs
            )
        ):
            raise _fail("candidate_record_invalid")
        base = {key: value for key, value in candidate.items() if key != "candidate_hash"}
        if candidate.get("candidate_hash") != canonical_hash(base):
            raise _fail("candidate_hash_mismatch")
        candidate_ids.append(candidate_id)
    if not candidate_ids or len(set(candidate_ids)) != len(candidate_ids):
        raise _fail("candidate_order_invalid")

    expected_drill_keys = {
        "drill_down_id",
        "ordered_candidate_ids",
        "inspected_candidate_ids",
        "selected_candidate_id",
        "tie_breaker",
        "status",
        "human_inspection_confirmed",
    }
    if (
        set(drill_down) != expected_drill_keys
        or drill_down.get("ordered_candidate_ids") != candidate_ids
        or drill_down.get("inspected_candidate_ids") != []
        or drill_down.get("selected_candidate_id") is not None
        or drill_down.get("status") != "inspection_required"
        or drill_down.get("human_inspection_confirmed") is not False
    ):
        raise _fail("drill_down_state_invalid")

    run_id = manifest.get("run_id")
    question_hash = manifest.get("question_hash")
    pack_fingerprint = manifest.get("pack_fingerprint")
    if (
        not isinstance(run_id, str)
        or not isinstance(question_hash, str)
        or not question_hash.startswith("hmac-sha256:")
        or not isinstance(pack_fingerprint, str)
        or not pack_fingerprint.startswith("sha256:")
        or summary.get("run_id") != run_id
        or mapping.get("run_id") != run_id
        or summary.get("question_hash") != question_hash
        or summary.get("pack_fingerprint") != pack_fingerprint
        or mapping.get("pack_fingerprint") != pack_fingerprint
        or summary.get("lane") != boundary.PRIVATE_VALIDATION_LANE
        or summary.get("candidate_count") != len(candidates)
        or summary.get("top_k") != manifest.get("top_k")
        or summary.get("drill_down_status") != "inspection_required"
        or summary.get("inspected_candidate_ids") != []
        or summary.get("selected_candidate_id") is not None
        or summary.get("human_inspection_confirmed") is not False
        or manifest.get("human_inspection_confirmed") is not False
        or summary.get("provider_call_performed") is not False
        or manifest.get("provider_call_performed") is not False
    ):
        raise _fail("run_metadata_incoherent")
    summary_hashes = summary.get("artifact_hashes")
    manifest_hashes = manifest.get("artifact_hashes")
    if (
        not isinstance(summary_hashes, dict)
        or not isinstance(manifest_hashes, dict)
        or summary_hashes.get(boundary.DERIVED_CANDIDATES)
        != manifest_hashes.get(boundary.DERIVED_CANDIDATES)
        or summary_hashes.get(boundary.DERIVED_DRILL_DOWN)
        != manifest_hashes.get(boundary.DERIVED_DRILL_DOWN)
    ):
        raise _fail("run_artifact_lineage_incoherent")
    versions = summary.get("versions")
    if (
        not isinstance(versions, dict)
        or not versions
        or any(not isinstance(key, str) or not isinstance(value, str) for key, value in versions.items())
    ):
        raise _fail("run_versions_invalid")
    return (
        manifest,
        mapping,
        summary,
        drill_down,
        candidates,
        verification.hygiene_warnings,
    )


def _question_pseudonymizer(
    manifest: dict[str, Any],
    mapping: dict[str, Any],
    display_question: str,
) -> PrivateRunPseudonymizer:
    try:
        secret = bytes.fromhex(mapping["run_secret_hex"])
        pseudonymizer = PrivateRunPseudonymizer(secret)
        calculated = pseudonymizer.question_hash(display_question)
    except (KeyError, TypeError, ValueError, PseudonymizationError) as error:
        raise _fail("restricted_question_binding_invalid") from error
    expected = manifest.get("question_hash")
    if not isinstance(expected, str) or not hmac.compare_digest(calculated, expected):
        raise _fail("display_question_does_not_match_run")
    return pseudonymizer


def _resolve_ranked_note_links(
    *,
    source: Path,
    raw_pack: parser_v14.ParserPackV14Raw,
    candidates: tuple[dict[str, Any], ...],
    mapping: dict[str, Any],
    pseudonymizer: PrivateRunPseudonymizer,
) -> tuple[CandidateNoteLink, ...]:
    mapping_candidates = mapping.get("candidates")
    mapping_conversations = mapping.get("conversations")
    if (
        not isinstance(mapping_candidates, list)
        or any(not isinstance(item, dict) for item in mapping_candidates)
        or not isinstance(mapping_conversations, list)
        or any(not isinstance(item, dict) for item in mapping_conversations)
    ):
        raise _fail("restricted_mapping_invalid")
    locator = ParserConversationNoteLocator(raw_pack)
    links: list[CandidateNoteLink] = []
    for candidate in candidates:
        candidate_rows = [
            item
            for item in mapping_candidates
            if item.get("pseudonymous_candidate_id") == candidate["candidate_id"]
        ]
        conversation_rows = [
            item
            for item in mapping_conversations
            if item.get("pseudonymous_conversation_id")
            == candidate["pseudonymous_conversation_id"]
        ]
        if len(candidate_rows) != 1 or len(conversation_rows) != 1:
            raise _fail("ranked_mapping_must_resolve_once")
        candidate_mapping = candidate_rows[0]
        conversation_mapping = conversation_rows[0]
        source_conversation_id = conversation_mapping.get("source_conversation_id")
        if (
            not isinstance(source_conversation_id, str)
            or candidate_mapping.get("source_conversation_id") != source_conversation_id
            or candidate_mapping.get("pseudonymous_conversation_id")
            != candidate["pseudonymous_conversation_id"]
            or pseudonymizer.conversation(source_conversation_id)
            != candidate["pseudonymous_conversation_id"]
        ):
            raise _fail("ranked_mapping_incoherent")
        relative_path = locator.resolve_existing(source_conversation_id, pack_root=source)
        links.append(
            CandidateNoteLink(
                candidate_id=candidate["candidate_id"],
                relative_note_path=relative_path,
            )
        )
    return tuple(links)


def _assert_projection_safety(
    *,
    markdown: str,
    manifest: dict[str, Any],
    mapping: dict[str, Any],
    source: Path,
    run: Path,
    output: Path,
) -> None:
    forbidden: set[str] = {
        str(source),
        str(run),
        str(output),
        str(manifest.get("question_hash", "")),
        str(mapping.get("run_secret_hex", "")),
    }
    mapping_candidates = mapping.get("candidates", [])
    mapping_conversations = mapping.get("conversations", [])
    for candidate in mapping_candidates:
        if isinstance(candidate, dict):
            forbidden.update(
                str(candidate.get(key, ""))
                for key in (
                    "source_conversation_id",
                    "corpus_conversation_id",
                    "corpus_candidate_id",
                )
            )
    for conversation in mapping_conversations:
        if not isinstance(conversation, dict):
            continue
        forbidden.update(
            str(conversation.get(key, ""))
            for key in (
                "source_conversation_id",
                "corpus_conversation_id",
            )
        )
        for message in conversation.get("messages", []):
            if isinstance(message, dict):
                forbidden.update(
                    str(message.get(key, ""))
                    for key in (
                        "source_message_id",
                        "source_node_id",
                        "corpus_message_id",
                    )
                )
    forbidden.discard("")
    forbidden.discard("None")
    if any(value in markdown for value in forbidden):
        raise _fail("forbidden_identity_or_path_in_projection")


@dataclass(frozen=True, slots=True)
class PrivateReviewPreviewResult:
    output_directory: Path
    run_id: str
    review_projection_id: str
    candidates: tuple[dict[str, Any], ...]
    note_links: tuple[CandidateNoteLink, ...]
    markdown: str
    content_hash: str
    versions: dict[str, str]
    run_hygiene_warnings: boundary.PrivateRunHygieneWarnings
    human_inspection_confirmed: bool = False
    inspected_candidate_ids: tuple[str, ...] = ()
    selected_candidate_id: str | None = None
    event_count: int = 0
    provider_call_performed: bool = False

    def console_report(self) -> dict[str, Any]:
        return {
            "operation": "project_verified_private_ranking",
            "status": "complete",
            "preview_version": PRIVATE_PREVIEW_VERSION,
            "run_id": self.run_id,
            "review_projection_id": self.review_projection_id,
            "candidate_count": len(self.candidates),
            "output_files": [PREVIEW_FILENAME],
            "content_hash": self.content_hash,
            "event_count": self.event_count,
            "human_inspection_confirmed": self.human_inspection_confirmed,
            "provider_call_performed": self.provider_call_performed,
            **self.run_hygiene_warnings.to_safe_dict(),
        }


def _render_verified_private_ranking(
    *,
    manifest: dict[str, Any],
    summary: dict[str, Any],
    candidates: tuple[dict[str, Any], ...],
    note_links: tuple[CandidateNoteLink, ...],
    display_question: str,
) -> tuple[str, str]:
    candidate_hash = manifest["artifact_hashes"][boundary.DERIVED_CANDIDATES]
    projection_seed = {
        "preview_version": PRIVATE_PREVIEW_VERSION,
        "run_id": manifest["run_id"],
        "candidate_artifact_hash": candidate_hash,
        "ordered_candidate_ids": [item["candidate_id"] for item in candidates],
    }
    projection_id = (
        "private-review-projection-"
        + canonical_hash(projection_seed).removeprefix("sha256:")[:20]
    )
    links_by_id = {link.candidate_id: link for link in note_links}
    rows = tuple(
        RankedReviewPreviewRow(
            candidate_id=candidate["candidate_id"],
            score=candidate["score"],
            reasons=tuple(candidate["reasons"]),
            evidence_refs=tuple(candidate["evidence_refs"]),
            note_link=links_by_id[candidate["candidate_id"]],
            drill_down_status="inspection_required",
        )
        for candidate in candidates
    )
    version_line = ",".join(
        f"{key}={value}" for key, value in sorted(summary["versions"].items())
    )
    projection = ReviewPreviewProjection(
        heading="# CPF private-validation candidate review preview",
        review_session_id=projection_id,
        scan_run_id=manifest["run_id"],
        scan_result_hash=candidate_hash,
        ledger_reference="not_started",
        projection_contract=PRIVATE_PREVIEW_VERSION,
        rows=rows,
        metadata=(
            ("Ranking source", "existing_verified_private_run"),
            ("Source class", boundary.SOURCE_CLASS),
            ("Pack fingerprint", manifest["pack_fingerprint"]),
            ("Ranking versions", version_line),
            ("Review events", "0"),
            ("Human inspection confirmed", "false"),
            ("Provider call performed", "false"),
        ),
        evidence_display="references",
    )
    return (
        render_ranked_review_preview_markdown(
            projection,
            display_question=display_question,
        ),
        projection_id,
    )


def _publish_preview(markdown: str, output: Path) -> None:
    temporary = Path(tempfile.mkdtemp(prefix=f".{output.name}.tmp-", dir=output.parent))
    published = False
    try:
        os.chmod(temporary, 0o700)
        preview_path = temporary / PREVIEW_FILENAME
        descriptor = os.open(preview_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(markdown.encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(preview_path, 0o600)
        if output.exists() or output.is_symlink():
            raise _fail("output_collision_detected")
        os.rename(temporary, output)
        published = True
    except PrivateReviewPreviewError:
        raise
    except OSError as error:
        raise _fail("publication_failed") from error
    finally:
        if not published and temporary.exists() and not temporary.is_symlink():
            shutil.rmtree(temporary)


def create_private_review_preview(
    *,
    input_directory: Path,
    run_directory: Path,
    output_directory: Path,
    question: str,
    lane: str | None,
    confirmed: bool,
    environment: Mapping[str, str] | None = None,
) -> PrivateReviewPreviewResult:
    """Project an existing verified ranking; no scanner is imported or called here."""
    boundary.require_private_validation_opt_in(
        lane=lane,
        confirmed=confirmed,
        environment=environment,
    )
    if not safe_demo_mode_enabled():
        raise _fail("safe_demo_mode_required")
    display_question = _validate_display_question(question)
    source, run, output = validate_private_preview_paths(
        input_directory,
        run_directory,
        output_directory,
    )
    before_run_hashes = _run_hashes(run)
    (
        manifest,
        mapping,
        summary,
        _drill_down,
        candidates,
        hygiene_warnings,
    ) = _load_verified_ranking(run)
    pseudonymizer = _question_pseudonymizer(manifest, mapping, display_question)
    try:
        raw_pack = parser_v14.read_parser_pack_v14(source)
        if raw_pack.source_hash != manifest.get("pack_fingerprint"):
            raise _fail("pack_fingerprint_mismatch")
        note_links = _resolve_ranked_note_links(
            source=source,
            raw_pack=raw_pack,
            candidates=candidates,
            mapping=mapping,
            pseudonymizer=pseudonymizer,
        )
        markdown, projection_id = _render_verified_private_ranking(
            manifest=manifest,
            summary=summary,
            candidates=candidates,
            note_links=note_links,
            display_question=display_question,
        )
        _assert_projection_safety(
            markdown=markdown,
            manifest=manifest,
            mapping=mapping,
            source=source,
            run=run,
            output=output,
        )
        try:
            final_source_hash = parser_v14.read_parser_pack_v14(source).source_hash
        except (OSError, ValueError, parser_v14.ParserPackV14Error) as error:
            raise _fail("pack_changed_during_projection") from error
        if final_source_hash != raw_pack.source_hash:
            raise _fail("pack_changed_during_projection")
    except PrivateReviewPreviewError:
        raise
    except ParserNoteLocationError as error:
        if "not_emitted" in str(error):
            raise _fail("locator_not_emitted") from error
        raise _fail("locator_resolution_failed") from error
    except (OSError, ValueError, parser_v14.ParserPackV14Error) as error:
        raise _fail("projection_validation_failed") from error
    if _run_hashes(run) != before_run_hashes:
        raise _fail("run_changed_during_projection")
    _publish_preview(markdown, output)
    content_hash = "sha256:" + hashlib.sha256(markdown.encode("utf-8")).hexdigest()
    return PrivateReviewPreviewResult(
        output_directory=output,
        run_id=manifest["run_id"],
        review_projection_id=projection_id,
        candidates=candidates,
        note_links=note_links,
        markdown=markdown,
        content_hash=content_hash,
        versions=dict(summary["versions"]),
        run_hygiene_warnings=hygiene_warnings,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lane", required=True)
    parser.add_argument("--confirm-private-validation", action="store_true")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--question", required=True)
    args = parser.parse_args(argv)
    try:
        result = create_private_review_preview(
            input_directory=args.input,
            run_directory=args.run_dir,
            output_directory=args.output,
            question=args.question,
            lane=args.lane,
            confirmed=args.confirm_private_validation,
        )
    except (
        PrivateReviewPreviewError,
        boundary.PrivateValidationBoundaryError,
        PseudonymizationError,
    ) as error:
        parser.error(str(error))
    print(canonical_json(result.console_report()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
