"""Deterministic, transcript-free Markdown projection for human review in Obsidian."""

from __future__ import annotations

from collections.abc import Mapping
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
    context_label = "Review question" if display_question is not None else "Review label"
    context_value = _display_context(
        display_question if display_question is not None else review_label,
        field_name=context_label,
    )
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

    lines = [
        "# CPF synthetic candidate review",
        "",
        f"- Review session: `{_cell(session.review_session_id)}`",
        f"- Scan run: `{_cell(session.scan_run_id)}`",
        f"- Scan result: `{_cell(session.scan_result_hash)}`",
        f"- Review ledger: `{_cell(ledger_hash)}`",
        f"- {context_label}: {context_value}",
        f"- Projection contract: `{MARKDOWN_PROJECTION_VERSION}`",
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
    ]
    for rank, candidate_id in enumerate(session.ordered_candidate_ids, start=1):
        candidate = candidates_by_id[candidate_id]
        state = states_by_id[candidate_id]
        link = links_by_id[candidate_id]
        reasons = "<br>".join(_cell(reason) for reason in candidate.reasons) or "none"
        classification = state.classification.value if state.classification else "unclassified"
        rationale = state.latest_human_rationale or "none"
        lines.append(
            "| "
            + " | ".join(
                (
                    str(rank),
                    f"`{_cell(candidate_id)}`",
                    f"{candidate.score:.6f}",
                    reasons,
                    str(len(candidate.evidence_refs)),
                    f"[Open Parser note](<{encode_parser_note_link_target(link.relative_note_path)}>)",
                    (
                        _cell(drill_down_statuses[candidate_id])
                        if drill_down_statuses is not None
                        else "not_supplied"
                    ),
                    classification,
                    _cell(rationale),
                    state.state.value,
                    state.decision.value,
                )
            )
            + " |"
        )
    return "\n".join(lines) + "\n"
