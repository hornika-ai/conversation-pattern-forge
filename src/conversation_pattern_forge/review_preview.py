"""Deterministic public preview of a synthetic Parser V1.4 review session."""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from conversation_pattern_forge.adapters.parser_pack_v14 import (
    ADAPTER_VERSION,
    ParserPackV14Error,
    ParserPackV14Raw,
    read_parser_pack_v14,
)
from conversation_pattern_forge.adapters.parser_pack_v14_normalizer import (
    NORMALIZER_VERSION,
    ParserPackV14Normalizer,
)
from conversation_pattern_forge.atlas.candidates import ConversationCandidate
from conversation_pattern_forge.privacy.sharing_policy import safe_demo_mode_enabled
from conversation_pattern_forge.public_vertical_slice import (
    PublicVerticalSliceResult,
    execute_public_vertical_slice_from_pack,
)
from conversation_pattern_forge.review.candidate_review import (
    CandidateReviewLedger,
    EffectiveCandidateState,
    ReviewSession,
)
from conversation_pattern_forge.review.markdown_projection import (
    DISPLAY_CONTEXT_MAX_CHARS,
    render_candidate_review_markdown,
)
from conversation_pattern_forge.review.note_locator import (
    CandidateNoteLink,
    ParserConversationNoteLocator,
    ParserNoteLocationError,
    resolve_candidate_note,
)
from conversation_pattern_forge.serialization import canonical_json


PREVIEW_VERSION = "public-synthetic-review-preview/1.0.0"
PREVIEW_FILENAME = "candidate-review-preview.md"
DEFAULT_TOP_K = 10
MAX_TOP_K = 10


class PublicReviewPreviewError(ValueError):
    """Fail-closed public preview error without payloads or absolute paths."""


def _fail(code: str) -> PublicReviewPreviewError:
    return PublicReviewPreviewError(f"public_review_preview:{code}")


def _is_within(path: Path, parent: Path) -> bool:
    return path == parent or path.is_relative_to(parent)


def _reject_unsafe_path_syntax(path: Path, *, code: str) -> None:
    if not path.is_absolute():
        raise _fail(f"{code}:absolute_path_required")
    if ".." in path.parts:
        raise _fail(f"{code}:traversal_refused")
    for candidate in (path, *path.parents):
        if candidate.is_symlink():
            raise _fail(f"{code}:symlink_refused")


def validate_preview_paths(
    input_directory: Path,
    output_directory: Path,
    *,
    repository_root: Path,
) -> tuple[Path, Path]:
    """Validate an explicit read-only input and a new external output directory."""
    source_raw = Path(input_directory)
    output_raw = Path(output_directory)
    _reject_unsafe_path_syntax(source_raw, code="input")
    _reject_unsafe_path_syntax(output_raw, code="output")
    try:
        source = source_raw.resolve(strict=True)
        source_mode = source.stat().st_mode
    except OSError as error:
        raise _fail("input:plain_directory_required") from error
    if not stat.S_ISDIR(source_mode):
        raise _fail("input:plain_directory_required")

    output = output_raw.resolve(strict=False)
    repository = repository_root.resolve(strict=True)
    if _is_within(output, repository):
        raise _fail("output:repository_path_refused")
    if output_raw.exists() or output_raw.is_symlink():
        raise _fail("output:new_directory_required")
    parent = output_raw.parent
    _reject_unsafe_path_syntax(parent, code="output_parent")
    try:
        resolved_parent = parent.resolve(strict=True)
        parent_mode = resolved_parent.stat().st_mode
    except OSError as error:
        raise _fail("output:plain_parent_required") from error
    if not stat.S_ISDIR(parent_mode) or _is_within(resolved_parent, repository):
        raise _fail("output:plain_external_parent_required")
    if _is_within(output, source) or _is_within(source, output):
        raise _fail("input_output_relationship_refused")
    return source, output


def _validate_question(question: str) -> str:
    if not isinstance(question, str) or not question.strip():
        raise _fail("non_empty_question_required")
    normalized = question.strip()
    if len(normalized) > DISPLAY_CONTEXT_MAX_CHARS:
        raise _fail("question_too_long")
    if any(ord(character) < 32 or ord(character) == 127 for character in normalized):
        raise _fail("question_control_characters_refused")
    return normalized


def _validate_top_k(top_k: int) -> None:
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= MAX_TOP_K:
        raise _fail("top_k_must_be_between_1_and_10")


def _inspection_statuses(
    scan: PublicVerticalSliceResult,
    candidates: tuple[ConversationCandidate, ...],
) -> dict[str, str]:
    required = {candidate.candidate_id for candidate in candidates}
    statuses: dict[str, str] = {}
    for state in scan.drill_down_states:
        if (
            state.status != "inspection_required"
            or state.inspected_candidate_ids
            or state.selected_candidate_id is not None
        ):
            raise _fail("review_state_mutation_refused")
        for candidate_id in state.ordered_candidate_ids:
            if candidate_id not in required:
                continue
            if candidate_id in statuses:
                raise _fail("candidate_drill_down_ambiguous")
            statuses[candidate_id] = state.status
    if set(statuses) != required:
        raise _fail("candidate_drill_down_unresolved")
    return statuses


@dataclass(frozen=True, slots=True)
class PublicReviewPreviewResult:
    scan: PublicVerticalSliceResult
    candidates: tuple[ConversationCandidate, ...]
    session: ReviewSession
    ledger: CandidateReviewLedger
    note_links: tuple[CandidateNoteLink, ...]
    drill_down_statuses: dict[str, str]
    markdown: str
    content_hash: str

    def console_report(self) -> dict[str, Any]:
        return {
            "operation": "public_synthetic_review_preview",
            "status": "complete",
            "preview_version": PREVIEW_VERSION,
            "scan_run_id": self.scan.scan_run.scan_run_id,
            "review_session_id": self.session.review_session_id,
            "candidate_count": len(self.candidates),
            "output_files": [PREVIEW_FILENAME],
            "content_hash": self.content_hash,
            "human_inspection_confirmed": False,
            "provider_call_performed": False,
        }


def project_public_review_preview(
    *,
    raw_pack: ParserPackV14Raw,
    scan: PublicVerticalSliceResult,
    input_directory: Path,
    display_question: str,
    top_k: int,
) -> PublicReviewPreviewResult:
    """Project one already-calculated public scan without invoking Atlas again."""
    _validate_top_k(top_k)
    normalized_question = _validate_question(display_question)
    if scan.request.human_request != normalized_question:
        raise _fail("display_question_does_not_match_scan")
    candidates = scan.candidates[:top_k]
    if not candidates:
        raise _fail("no_candidates")
    locator = ParserConversationNoteLocator(raw_pack)
    note_links = tuple(
        resolve_candidate_note(
            candidate,
            scan.pack,
            locator,
            pack_root=input_directory,
        )
        for candidate in candidates
    )
    session = ReviewSession.create(
        scan_run_id=scan.scan_run.scan_run_id,
        scan_result_hash=scan.scan_run.result_hash,
        discovery_request_id=scan.request.request_id,
        ordered_candidate_ids=tuple(candidate.candidate_id for candidate in candidates),
        created_at=scan.request.created_at,
    )
    ledger = CandidateReviewLedger(session=session)
    states = ledger.effective_states()
    if ledger.events or any(
        state.state is not EffectiveCandidateState.DISCOVERED or state.inspected
        for state in states
    ):
        raise _fail("review_state_mutation_refused")
    drill_down_statuses = _inspection_statuses(scan, candidates)
    markdown = render_candidate_review_markdown(
        session,
        candidates,
        states,
        note_links,
        ledger_hash=ledger.ledger_hash,
        display_question=normalized_question,
        drill_down_statuses=drill_down_statuses,
    )
    content_hash = "sha256:" + hashlib.sha256(markdown.encode("utf-8")).hexdigest()
    return PublicReviewPreviewResult(
        scan=scan,
        candidates=candidates,
        session=session,
        ledger=ledger,
        note_links=note_links,
        drill_down_statuses=drill_down_statuses,
        markdown=markdown,
        content_hash=content_hash,
    )


def build_public_review_preview(
    input_directory: Path,
    question: str,
    *,
    top_k: int = DEFAULT_TOP_K,
    repository_root: Path,
) -> PublicReviewPreviewResult:
    """Build a preview in memory without publishing files or review events."""
    if not safe_demo_mode_enabled():
        raise _fail("safe_demo_mode_required")
    _validate_top_k(top_k)
    display_question = _validate_question(question)
    try:
        raw_pack = read_parser_pack_v14(input_directory)
        pack = ParserPackV14Normalizer().normalize(raw_pack, source_class="synthetic")
        scan = execute_public_vertical_slice_from_pack(
            pack,
            display_question,
            repository_root=repository_root,
            adapter_version=ADAPTER_VERSION,
            normalizer_version=NORMALIZER_VERSION,
        )
        return project_public_review_preview(
            raw_pack=raw_pack,
            scan=scan,
            input_directory=input_directory,
            display_question=display_question,
            top_k=top_k,
        )
    except PublicReviewPreviewError:
        raise
    except ParserNoteLocationError:
        raise
    except ParserPackV14Error:
        raise
    except (OSError, ValueError) as error:
        raise _fail("build_failed") from error


def _publish_preview(result: PublicReviewPreviewResult, output: Path) -> None:
    temporary = Path(
        tempfile.mkdtemp(prefix=f".{output.name}.tmp-", dir=output.parent)
    )
    published = False
    try:
        os.chmod(temporary, 0o700)
        preview_path = temporary / PREVIEW_FILENAME
        descriptor = os.open(preview_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(result.markdown.encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(preview_path, 0o600)
        if output.exists() or output.is_symlink():
            raise _fail("output:collision_detected")
        os.rename(temporary, output)
        published = True
    except PublicReviewPreviewError:
        raise
    except OSError as error:
        raise _fail("publication_failed") from error
    finally:
        if not published and temporary.exists() and not temporary.is_symlink():
            shutil.rmtree(temporary)


def create_public_review_preview(
    *,
    input_directory: Path,
    output_directory: Path,
    question: str,
    top_k: int = DEFAULT_TOP_K,
    repository_root: Path,
) -> PublicReviewPreviewResult:
    """Validate, build, and atomically publish one deterministic Markdown preview."""
    source, output = validate_preview_paths(
        input_directory,
        output_directory,
        repository_root=repository_root,
    )
    result = build_public_review_preview(
        source,
        question,
        top_k=top_k,
        repository_root=repository_root,
    )
    _publish_preview(result, output)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--question", required=True)
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    args = parser.parse_args(argv)
    repository_root = Path(__file__).resolve().parents[2]
    try:
        result = create_public_review_preview(
            input_directory=args.input,
            output_directory=args.output,
            question=args.question,
            top_k=args.top_k,
            repository_root=repository_root,
        )
    except (PublicReviewPreviewError, ParserPackV14Error, ParserNoteLocationError) as error:
        parser.error(str(error))
    print(canonical_json(result.console_report()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
