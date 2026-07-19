"""Deterministic, transcript-free Markdown projection for human review in Obsidian."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import quote

from conversation_pattern_forge.atlas.candidates import ConversationCandidate
from conversation_pattern_forge.review.candidate_review import (
    CandidateEffectiveReviewState,
    ReviewSession,
)
from conversation_pattern_forge.review.note_locator import (
    CandidateNoteLink,
    validate_relative_markdown_path,
)


MARKDOWN_PROJECTION_VERSION = "obsidian-candidate-review/1.2.0"
DISPLAY_CONTEXT_MAX_CHARS = 300


def _has_control_characters(value: str) -> bool:
    return any(ord(character) < 32 or ord(character) == 127 for character in value)


@dataclass(frozen=True, slots=True)
class RankedReviewPreviewRow:
    """Already-ranked, transcript-free data accepted by the projection boundary."""

    candidate_id: str
    score: float
    reasons: tuple[str, ...]
    evidence_refs: tuple[str, ...]
    note_link: CandidateNoteLink
    drill_down_status: str
    classification: str = "unclassified"
    human_rationale: str = "none"
    effective_state: str = "discovered"
    decision: str = "undecided"

    def __post_init__(self) -> None:
        if not self.candidate_id or self.note_link.candidate_id != self.candidate_id:
            raise ValueError("ranked preview row requires one matching candidate note link")
        if isinstance(self.score, bool) or not isinstance(self.score, (int, float)):
            raise ValueError("ranked preview row requires a numeric score")
        if any(not isinstance(reason, str) or not reason for reason in self.reasons):
            raise ValueError("ranked preview reasons must be non-empty strings")
        if any(not isinstance(ref, str) or not ref for ref in self.evidence_refs):
            raise ValueError("ranked preview evidence refs must be non-empty strings")
        rendered_values = (
            self.candidate_id,
            *self.reasons,
            *self.evidence_refs,
            self.classification,
            self.human_rationale,
            self.effective_state,
            self.decision,
        )
        if any(_has_control_characters(value) for value in rendered_values):
            raise ValueError("ranked preview row must not contain control characters")
        if self.drill_down_status not in {"inspection_required", "not_supplied"}:
            raise ValueError("ranked preview row has an unsupported drill-down status")


@dataclass(frozen=True, slots=True)
class ReviewPreviewProjection:
    """Safe metadata for rendering one precomputed ranking without rescanning."""

    heading: str
    review_session_id: str
    scan_run_id: str
    scan_result_hash: str
    ledger_reference: str
    projection_contract: str
    rows: tuple[RankedReviewPreviewRow, ...]
    metadata: tuple[tuple[str, str], ...] = ()
    evidence_display: str = "count"

    def __post_init__(self) -> None:
        if not self.heading.startswith("# CPF "):
            raise ValueError("review preview heading must use the CPF review namespace")
        if not self.review_session_id or not self.scan_run_id or not self.rows:
            raise ValueError("review preview projection identity and rows are required")
        if not _is_namespaced_sha256(self.scan_result_hash):
            raise ValueError("review preview requires a namespaced ranking hash")
        if self.ledger_reference != "not_started" and not _is_namespaced_sha256(
            self.ledger_reference
        ):
            raise ValueError("review preview requires a verified ledger hash or not_started")
        candidate_ids = tuple(row.candidate_id for row in self.rows)
        if len(set(candidate_ids)) != len(candidate_ids):
            raise ValueError("review preview candidate ids must be unique")
        if self.evidence_display not in {"count", "references"}:
            raise ValueError("review preview evidence display is unsupported")
        if any(
            not isinstance(label, str)
            or not label
            or not isinstance(value, str)
            or not value
            for label, value in self.metadata
        ):
            raise ValueError("review preview metadata must contain non-empty strings")
        rendered_values = (
            self.heading,
            self.review_session_id,
            self.scan_run_id,
            self.scan_result_hash,
            self.ledger_reference,
            self.projection_contract,
            *(item for pair in self.metadata for item in pair),
        )
        if any(_has_control_characters(value) for value in rendered_values):
            raise ValueError("review preview metadata must not contain control characters")


def _cell(value: object) -> str:
    rendered = str(value)
    for source, replacement in (
        ("&", "&amp;"),
        ("<", "&lt;"),
        (">", "&gt;"),
        ("|", "\\|"),
        ("`", "\\`"),
        ("[", "\\["),
        ("]", "\\]"),
    ):
        rendered = rendered.replace(source, replacement)
    return rendered


def _display_context(value: str, *, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be non-blank")
    if len(value) > DISPLAY_CONTEXT_MAX_CHARS:
        raise ValueError(
            f"{field_name} must not exceed {DISPLAY_CONTEXT_MAX_CHARS} characters"
        )
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise ValueError(f"{field_name} must not contain control characters")
    return _cell(value)


def _is_namespaced_sha256(value: str) -> bool:
    digest = value.removeprefix("sha256:")
    return (
        value.startswith("sha256:")
        and len(digest) == 64
        and all(character in "0123456789abcdef" for character in digest)
    )


def encode_parser_note_link_target(relative_path: str) -> str:
    """Encode a validated pack-relative path for a Markdown link destination."""
    return quote(validate_relative_markdown_path(relative_path), safe="/-._~")


def render_ranked_review_preview_markdown(
    projection: ReviewPreviewProjection,
    *,
    display_question: str | None = None,
    review_label: str | None = None,
) -> str:
    """Render an already-ranked projection; calculation is intentionally unavailable."""
    if (display_question is None) == (review_label is None):
        raise ValueError("review projection requires exactly one display question or label")
    context_label = "Review question" if display_question is not None else "Review label"
    context_value = _display_context(
        display_question if display_question is not None else review_label,
        field_name=context_label,
    )
    lines = [
        projection.heading,
        "",
        f"- Review session: `{_cell(projection.review_session_id)}`",
        f"- Scan run: `{_cell(projection.scan_run_id)}`",
        f"- Scan result: `{_cell(projection.scan_result_hash)}`",
        f"- Review ledger: `{_cell(projection.ledger_reference)}`",
        f"- {context_label}: {context_value}",
        f"- Projection contract: `{_cell(projection.projection_contract)}`",
    ]
    lines.extend(
        f"- {_cell(label)}: `{_cell(value)}`" for label, value in projection.metadata
    )
    lines.extend(
        (
            (
                "- Evidence ownership: Parser owns the conversation note; "
                "CPF does not duplicate its transcript."
            ),
            "",
            (
                "| Rank | Candidate | Score | Reasons | Evidence refs | Parser note | "
                "Drill-down | Classification | Human rationale | Effective state | Decision |"
            ),
            "| ---: | --- | ---: | --- | ---: | --- | --- | --- | --- | --- | --- |",
        )
    )
    for rank, row in enumerate(projection.rows, start=1):
        reasons = "<br>".join(_cell(reason) for reason in row.reasons) or "none"
        evidence = (
            str(len(row.evidence_refs))
            if projection.evidence_display == "count"
            else "<br>".join(_cell(ref) for ref in row.evidence_refs)
        )
        lines.append(
            "| "
            + " | ".join(
                (
                    str(rank),
                    f"`{_cell(row.candidate_id)}`",
                    f"{row.score:.6f}",
                    reasons,
                    evidence,
                    (
                        "[Open Parser note](<"
                        f"{encode_parser_note_link_target(row.note_link.relative_note_path)}>)"
                    ),
                    _cell(row.drill_down_status),
                    _cell(row.classification),
                    _cell(row.human_rationale),
                    _cell(row.effective_state),
                    _cell(row.decision),
                )
            )
            + " |"
        )
    return "\n".join(lines) + "\n"


def render_candidate_review_markdown(
    session: ReviewSession,
    candidates: tuple[ConversationCandidate, ...],
    states: tuple[CandidateEffectiveReviewState, ...],
    note_links: tuple[CandidateNoteLink, ...],
    *,
    ledger_hash: str,
    display_question: str | None = None,
    review_label: str | None = None,
    drill_down_statuses: Mapping[str, str] | None = None,
) -> str:
    """Render only review metadata and an opaque link to the Parser-owned note."""
    if not _is_namespaced_sha256(ledger_hash):
        raise ValueError("review projection requires the verified ledger hash")
    if (display_question is None) == (review_label is None):
        raise ValueError("review projection requires exactly one display question or label")
    candidates_by_id = {item.candidate_id: item for item in candidates}
    states_by_id = {item.candidate_id: item for item in states}
    links_by_id = {item.candidate_id: item for item in note_links}
    required = set(session.ordered_candidate_ids)
    if (
        set(candidates_by_id) != required
        or set(states_by_id) != required
        or set(links_by_id) != required
    ):
        raise ValueError("review projection inputs must exactly match the review session")
    if drill_down_statuses is not None:
        if set(drill_down_statuses) != required:
            raise ValueError("drill-down statuses must exactly match the review session")
        if any(value != "inspection_required" for value in drill_down_statuses.values()):
            raise ValueError("review preview requires inspection_required drill-down state")

    rows: list[RankedReviewPreviewRow] = []
    for candidate_id in session.ordered_candidate_ids:
        candidate = candidates_by_id[candidate_id]
        state = states_by_id[candidate_id]
        link = links_by_id[candidate_id]
        rows.append(
            RankedReviewPreviewRow(
                candidate_id=candidate_id,
                score=candidate.score,
                reasons=candidate.reasons,
                evidence_refs=candidate.evidence_refs,
                note_link=link,
                drill_down_status=(
                    drill_down_statuses[candidate_id]
                    if drill_down_statuses is not None
                    else "not_supplied"
                ),
                classification=(
                    state.classification.value if state.classification else "unclassified"
                ),
                human_rationale=state.latest_human_rationale or "none",
                effective_state=state.state.value,
                decision=state.decision.value,
            )
        )
    projection = ReviewPreviewProjection(
        heading="# CPF synthetic candidate review",
        review_session_id=session.review_session_id,
        scan_run_id=session.scan_run_id,
        scan_result_hash=session.scan_result_hash,
        ledger_reference=ledger_hash,
        projection_contract=MARKDOWN_PROJECTION_VERSION,
        rows=tuple(rows),
    )
    return render_ranked_review_preview_markdown(
        projection,
        display_question=display_question,
        review_label=review_label,
    )
