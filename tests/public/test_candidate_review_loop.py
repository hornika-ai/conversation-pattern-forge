from __future__ import annotations

import hashlib
import json
import re
from dataclasses import replace
from pathlib import Path
from urllib.parse import unquote

import pytest

from conversation_pattern_forge.core.workflow import require_pattern_assessment_lineage
from conversation_pattern_forge.discovery.corpus_approval import ApprovalPermissions
from conversation_pattern_forge.discovery.review_bridge import (
    approve_selected_candidates,
    freeze_approved_synthetic_candidates,
)
from conversation_pattern_forge.public_vertical_slice import (
    PARSER_V14_FORMAT,
    execute_public_vertical_slice,
)
from conversation_pattern_forge.adapters.parser_pack_v14 import read_parser_pack_v14
from conversation_pattern_forge.review.candidate_review import (
    CandidateDecisionState,
    CandidateReviewLedger,
    EffectiveCandidateState,
    HUMAN_RATIONALE_MAX_CHARS,
    ReviewClassification,
    ReviewSession,
)
from conversation_pattern_forge.review.markdown_projection import (
    encode_parser_note_link_target,
    render_candidate_review_markdown,
)
from conversation_pattern_forge.review.note_locator import (
    LOCATOR_CONTRACT_STATUS,
    ParserConversationNoteLocator,
    ParserNoteLocationError,
    resolve_candidate_note,
    validate_relative_markdown_path,
)
from tests.public.parser_v14_fixture import build_extended_pack, read_jsonl, write_jsonl


QUESTION = "alpha motion draft prompt deliver output"
ALTERNATE_DISPLAY_QUESTION = "beta renderer draft prompt compare output"
DISPLAY_LABEL = "Synthetic alpha review | [[not-a-link]] <not-html>"
CREATED_AT = "2026-07-18T10:00:00Z"
ALPHA_NOTE = "10_Conversations/2000/01/2000-01-01 - Synthetic alpha.md"
BETA_NOTE = "10_Conversations/2000/01/2000-01-01 - Synthetic beta.md"
def _execute(root_dir: Path, destination: Path):
    pack = build_extended_pack(root_dir, destination)
    result = execute_public_vertical_slice(
        pack,
        QUESTION,
        repository_root=root_dir,
        pack_format=PARSER_V14_FORMAT,
    )
    session = ReviewSession.create(
        scan_run_id=result.scan_run.scan_run_id,
        scan_result_hash=result.scan_run.result_hash,
        discovery_request_id=result.request.request_id,
        ordered_candidate_ids=tuple(item.candidate_id for item in result.candidates),
        created_at=CREATED_AT,
    )
    return pack, result, session


def _reader_locator(pack_root: Path) -> ParserConversationNoteLocator:
    return ParserConversationNoteLocator(read_parser_pack_v14(pack_root))


def _tree_hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _selected_ledger(session: ReviewSession, candidate_id: str) -> CandidateReviewLedger:
    ledger = CandidateReviewLedger(session=session)
    ledger = ledger.append(
        candidate_id=candidate_id,
        action="inspect",
        recorded_at="2026-07-18T10:01:00Z",
    )
    ledger = ledger.append(
        candidate_id=candidate_id,
        action="classify",
        classification="relevant",
        recorded_at="2026-07-18T10:02:00Z",
        human_rationale="Synthetic evidence matches the requested review scope.",
    )
    return ledger.append(
        candidate_id=candidate_id,
        action="select",
        recorded_at="2026-07-18T10:03:00Z",
        human_rationale="Selected for a separate local-analysis approval decision.",
    )


def test_review_events_are_append_only_and_effective_state_is_deterministic(
    root_dir: Path, tmp_path: Path
):
    _, result, session = _execute(root_dir, tmp_path / "review-events")
    assert session == ReviewSession.create(
        scan_run_id=result.scan_run.scan_run_id,
        scan_result_hash=result.scan_run.result_hash,
        discovery_request_id=result.request.request_id,
        ordered_candidate_ids=tuple(item.candidate_id for item in result.candidates),
        created_at=CREATED_AT,
    )
    candidate_id = session.ordered_candidate_ids[0]
    empty = CandidateReviewLedger(session=session)

    discovered = empty.effective_states()[0]
    assert discovered.state is EffectiveCandidateState.DISCOVERED
    assert discovered.inspected is False
    assert discovered.classification is None

    with pytest.raises(ValueError, match="unknown candidate"):
        empty.append(
            candidate_id="candidate-unknown",
            action="inspect",
            recorded_at="2026-07-18T10:01:00Z",
        )
    with pytest.raises(ValueError, match="unknown candidate classification"):
        empty.append(
            candidate_id=candidate_id,
            action="classify",
            classification="maybe",
            recorded_at="2026-07-18T10:01:00Z",
        )
    with pytest.raises(ValueError, match="inspected before classification"):
        empty.append(
            candidate_id=candidate_id,
            action="classify",
            classification="relevant",
            recorded_at="2026-07-18T10:01:00Z",
        )
    with pytest.raises(ValueError, match="classified before selection"):
        empty.append(
            candidate_id=candidate_id,
            action="select",
            recorded_at="2026-07-18T10:01:00Z",
        )

    inspected = empty.append(
        candidate_id=candidate_id,
        action="inspect",
        recorded_at="2026-07-18T10:01:00Z",
    )
    inspected_state = inspected.effective_states()[0]
    assert inspected_state.state is EffectiveCandidateState.INSPECTED
    assert inspected_state.classification is None

    relevant = inspected.append(
        candidate_id=candidate_id,
        action="classify",
        classification="relevant",
        recorded_at="2026-07-18T10:02:00Z",
        human_rationale="Synthetic rationale for the first classification.",
    )
    relevant_state = relevant.effective_states()[0]
    assert relevant_state.state is EffectiveCandidateState.CLASSIFIED
    assert relevant_state.classification is ReviewClassification.RELEVANT
    assert relevant_state.decision is CandidateDecisionState.UNDECIDED
    assert (
        relevant_state.latest_human_rationale
        == "Synthetic rationale for the first classification."
    )

    conflicting = relevant.append(
        candidate_id=candidate_id,
        action="classify",
        classification="not_relevant",
        recorded_at="2026-07-18T10:03:00Z",
        human_rationale="Synthetic correction after a second human review.",
    )
    rejected = conflicting.append(
        candidate_id=candidate_id,
        action="reject",
        recorded_at="2026-07-18T10:04:00Z",
    )
    assert tuple(event.classification for event in rejected.events) == (
        None,
        ReviewClassification.RELEVANT,
        ReviewClassification.NOT_RELEVANT,
        None,
    )
    assert tuple(event.human_rationale for event in rejected.events) == (
        None,
        "Synthetic rationale for the first classification.",
        "Synthetic correction after a second human review.",
        None,
    )
    final_state = rejected.effective_states()[0]
    assert final_state.state is EffectiveCandidateState.REJECTED
    assert final_state.classification is ReviewClassification.NOT_RELEVANT
    assert (
        final_state.latest_human_rationale
        == "Synthetic correction after a second human review."
    )
    assert final_state.event_count == 4
    assert rejected.verify_integrity() is True

    repeat = CandidateReviewLedger(session=session)
    for event in rejected.events:
        repeat = repeat.append(
            candidate_id=event.candidate_id,
            action=event.action,
            classification=event.classification,
            recorded_at=event.recorded_at,
            human_rationale=event.human_rationale,
        )
    assert repeat == rejected
    assert repeat.to_dict() == rejected.to_dict()
    assert repeat.ledger_hash == rejected.ledger_hash

    tampered = replace(rejected.events[0], event_hash="sha256:" + "0" * 64)
    with pytest.raises(ValueError, match="hash mismatch"):
        CandidateReviewLedger(
            session=session,
            events=(tampered, *rejected.events[1:]),
        ).verify_integrity()

    rationale_tamper = replace(
        relevant.events[-1],
        human_rationale="Different but syntactically valid synthetic rationale.",
    )
    with pytest.raises(ValueError, match="hash mismatch"):
        CandidateReviewLedger(
            session=session,
            events=(*relevant.events[:-1], rationale_tamper),
        ).verify_integrity()


def test_human_rationale_is_optional_bounded_exact_and_never_inferred(
    root_dir: Path, tmp_path: Path
):
    _, result, session = _execute(root_dir, tmp_path / "rationale")
    candidate_id = session.ordered_candidate_ids[0]
    inspected = CandidateReviewLedger(session=session).append(
        candidate_id=candidate_id,
        action="inspect",
        recorded_at="2026-07-18T11:00:00Z",
    )
    without_rationale = inspected.append(
        candidate_id=candidate_id,
        action="classify",
        classification="relevant",
        recorded_at="2026-07-18T11:01:00Z",
    )
    assert without_rationale.events[-1].human_rationale is None
    assert without_rationale.effective_states()[0].latest_human_rationale is None

    exact_rationale = "R" * HUMAN_RATIONALE_MAX_CHARS
    with_rationale = inspected.append(
        candidate_id=candidate_id,
        action="classify",
        classification="relevant",
        recorded_at="2026-07-18T11:01:00Z",
        human_rationale=exact_rationale,
    )
    assert with_rationale.events[-1].human_rationale == exact_rationale
    assert with_rationale.events[-1].to_dict()["human_rationale"] == exact_rationale
    assert with_rationale.ledger_hash != without_rationale.ledger_hash
    serialized = json.dumps(with_rationale.to_dict(), sort_keys=True)
    assert exact_rationale in serialized
    assert QUESTION not in serialized
    for conversation in result.pack.conversations:
        for message in conversation.messages:
            if message.content:
                assert message.content not in serialized

    for invalid in (
        "   ",
        "synthetic\ncontrol",
        "synthetic\tcontrol",
        "R" * (HUMAN_RATIONALE_MAX_CHARS + 1),
    ):
        with pytest.raises(ValueError, match="human rationale"):
            inspected.append(
                candidate_id=candidate_id,
                action="classify",
                classification="relevant",
                recorded_at="2026-07-18T11:01:00Z",
                human_rationale=invalid,
            )


def test_terminal_decisions_require_append_only_reopen_before_correction(
    root_dir: Path, tmp_path: Path
):
    _, _, session = _execute(root_dir, tmp_path / "reopen")
    candidate_id = session.ordered_candidate_ids[0]
    selected = _selected_ledger(session, candidate_id)
    selected_events = selected.events
    selected_hash = selected.ledger_hash
    reopened = selected.append(
        candidate_id=candidate_id,
        action="reopen",
        recorded_at="2026-07-18T10:04:00Z",
        human_rationale="Correcting the prior synthetic selection decision.",
    )
    reopened_state = reopened.effective_states()[0]
    assert reopened.events[:-1] == selected_events
    assert reopened.ledger_hash != selected_hash
    assert reopened_state.state is EffectiveCandidateState.CLASSIFIED
    assert reopened_state.inspected is True
    assert reopened_state.classification is ReviewClassification.RELEVANT
    assert reopened_state.decision is CandidateDecisionState.UNDECIDED

    selected_again = reopened.append(
        candidate_id=candidate_id,
        action="select",
        recorded_at="2026-07-18T10:05:00Z",
        human_rationale="Selection explicitly confirmed after reopening.",
    )
    assert selected_again.effective_states()[0].state is EffectiveCandidateState.SELECTED
    assert selected_again.events[: len(selected_events)] == selected_events

    inspected = CandidateReviewLedger(session=session).append(
        candidate_id=candidate_id,
        action="inspect",
        recorded_at="2026-07-18T12:00:00Z",
    )
    classified = inspected.append(
        candidate_id=candidate_id,
        action="classify",
        classification="false_positive",
        recorded_at="2026-07-18T12:01:00Z",
    )
    rejected = classified.append(
        candidate_id=candidate_id,
        action="reject",
        recorded_at="2026-07-18T12:02:00Z",
    )
    reopened_rejection = rejected.append(
        candidate_id=candidate_id,
        action="reopen",
        recorded_at="2026-07-18T12:03:00Z",
    )
    rejection_state = reopened_rejection.effective_states()[0]
    assert rejection_state.state is EffectiveCandidateState.CLASSIFIED
    assert rejection_state.classification is ReviewClassification.FALSE_POSITIVE
    assert rejection_state.decision is CandidateDecisionState.UNDECIDED

    nonterminal_ledgers = (
        CandidateReviewLedger(session=session),
        inspected,
        classified,
    )
    for ledger in nonterminal_ledgers:
        with pytest.raises(ValueError, match="selected or rejected"):
            ledger.append(
                candidate_id=candidate_id,
                action="reopen",
                recorded_at="2026-07-18T12:04:00Z",
            )


@pytest.mark.parametrize(
    "value",
    (
        "/tmp/note.md",
        "10_Conversations/../note.md",
        "10_Conversations/./note.md",
        "10_Conversations//note.md",
        "10_Conversations/note.txt",
        "10_Conversations\\note.md",
        "10_Conversations/control\nheading.md",
    ),
)
def test_note_locator_rejects_uncontrolled_paths(value: str):
    with pytest.raises(ValueError):
        validate_relative_markdown_path(value)


def test_parser_v14_contract_publishes_official_note_locator_relation(root_dir: Path):
    contract = root_dir / "contracts/upstream/parser/openai-obsidian-pack-v1.4"
    conversation_schema = json.loads(
        (contract / "conversation-record.schema.json").read_text(encoding="utf-8")
    )
    conversation_rows = (
        contract / "synthetic-example/pack/90_Evidence/conversations.jsonl"
    ).read_text(encoding="utf-8")
    assert "relative_note_path" not in conversation_schema["properties"]
    assert "relative_note_path" not in conversation_rows
    raw = read_parser_pack_v14(
        contract / "synthetic-example/pack"
    )
    assert raw.conversation_note_locator.state == "emitted"
    assert raw.conversation_note_locator.relative_path == (
        "40_Views/conversation_note_locators.jsonl"
    )
    assert raw.conversation_note_locator.record_count == 2
    assert tuple(item.relative_note_path for item in raw.conversation_note_locators) == (
        ALPHA_NOTE,
        BETA_NOTE,
    )
    assert LOCATOR_CONTRACT_STATUS == "producer_relation_available"


def test_not_emitted_locator_resolution_fails_with_explicit_state(
    root_dir: Path, tmp_path: Path
):
    pack = build_extended_pack(root_dir, tmp_path / "not-emitted")
    (pack / "40_Views/conversation_note_locators.jsonl").unlink()
    manifest_path = pack / "90_Evidence/pack_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["navigation"]["conversation_note_locator"] = {
        "state": "not_emitted",
        "relative_path": None,
        "record_count": 0,
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    raw = read_parser_pack_v14(pack)
    with pytest.raises(ParserNoteLocationError, match="not_emitted"):
        ParserConversationNoteLocator(raw)


def test_synthetic_note_resolution_and_markdown_projection_are_bounded(
    root_dir: Path, tmp_path: Path
):
    pack_root, result, session = _execute(root_dir, tmp_path / "projection")
    before = _tree_hashes(pack_root)
    locator = _reader_locator(pack_root)
    links = tuple(
        resolve_candidate_note(
            candidate,
            result.pack,
            locator,
            pack_root=pack_root,
        )
        for candidate in result.candidates
    )
    with pytest.raises(ParserNoteLocationError, match="unknown_conversation"):
        locator.resolve("contract-conversation-unknown")

    untouched = CandidateReviewLedger(session=session)
    untouched_serialized = untouched.to_dict()
    assert all(
        state.state is EffectiveCandidateState.DISCOVERED
        for state in untouched.effective_states()
    )
    assert untouched.to_dict() == untouched_serialized

    ledger = _selected_ledger(session, session.ordered_candidate_ids[0])
    first = render_candidate_review_markdown(
        session,
        result.candidates,
        ledger.effective_states(),
        links,
        ledger_hash=ledger.ledger_hash,
        display_question=QUESTION,
    )
    second = render_candidate_review_markdown(
        session,
        result.candidates,
        ledger.effective_states(),
        links,
        ledger_hash=ledger.ledger_hash,
        display_question=QUESTION,
    )
    assert first == second
    assert "[Open Parser note](<10_Conversations/" in first
    assert "%20-%20Synthetic%20alpha.md>)" in first
    assert str(pack_root) not in first
    assert f"Review question: {QUESTION}" in first
    assert "Selected for a separate local-analysis approval decision." in first
    ledger_serialized = json.dumps(ledger.to_dict(), sort_keys=True)
    assert QUESTION not in ledger_serialized
    assert QUESTION not in json.dumps([link.to_dict() for link in links], sort_keys=True)

    labeled = render_candidate_review_markdown(
        session,
        result.candidates,
        ledger.effective_states(),
        links,
        ledger_hash=ledger.ledger_hash,
        review_label=DISPLAY_LABEL,
    )
    assert DISPLAY_LABEL not in labeled
    assert "Review label: Synthetic alpha review \\| \\[\\[not-a-link\\]\\]" in labeled
    assert "&lt;not-html&gt;" in labeled
    with pytest.raises(ValueError, match="exactly one"):
        render_candidate_review_markdown(
            session,
            result.candidates,
            ledger.effective_states(),
            links,
            ledger_hash=ledger.ledger_hash,
        )
    with pytest.raises(ValueError, match="control characters"):
        render_candidate_review_markdown(
            session,
            result.candidates,
            ledger.effective_states(),
            links,
            ledger_hash=ledger.ledger_hash,
            review_label="Synthetic label\n# injected heading",
        )
    for conversation in result.pack.conversations:
        assert conversation.source_identity is not None
        assert conversation.source_identity.conversation_id not in first
        for message in conversation.messages:
            if message.content:
                assert message.content not in first
            if message.source_identity is not None:
                assert message.source_identity.node_id not in first
    assert _tree_hashes(pack_root) == before


def test_special_character_note_path_is_encoded_only_at_markdown_boundary(
    root_dir: Path, tmp_path: Path
):
    pack_root = build_extended_pack(root_dir, tmp_path / "special-path")
    old_relative = ALPHA_NOTE
    special_relative = (
        "10_Conversations/2000/01/2000-01-01 - C# [draft] | branch^note.md"
    )
    pack_root.joinpath(*Path(old_relative).parts).rename(
        pack_root.joinpath(*Path(special_relative).parts)
    )
    locator_path = pack_root / "40_Views/conversation_note_locators.jsonl"
    records = read_jsonl(locator_path)
    records[0]["relative_note_path"] = special_relative
    write_jsonl(locator_path, records)

    result = execute_public_vertical_slice(
        pack_root,
        QUESTION,
        repository_root=root_dir,
        pack_format=PARSER_V14_FORMAT,
    )
    session = ReviewSession.create(
        scan_run_id=result.scan_run.scan_run_id,
        scan_result_hash=result.scan_run.result_hash,
        discovery_request_id=result.request.request_id,
        ordered_candidate_ids=tuple(item.candidate_id for item in result.candidates),
        created_at=CREATED_AT,
    )
    locator = _reader_locator(pack_root)
    links = tuple(
        resolve_candidate_note(candidate, result.pack, locator, pack_root=pack_root)
        for candidate in result.candidates
    )
    special_link = next(
        link for link in links if link.relative_note_path == special_relative
    )
    assert special_link.relative_note_path == special_relative
    encoded = encode_parser_note_link_target(special_relative)
    assert unquote(encoded) == special_relative
    assert all(character not in encoded for character in " []|#^")

    ledger = _selected_ledger(session, session.ordered_candidate_ids[0])
    markdown = render_candidate_review_markdown(
        session,
        result.candidates,
        ledger.effective_states(),
        links,
        ledger_hash=ledger.ledger_hash,
        review_label="Synthetic special-character locator review",
    )
    targets = re.findall(r"\[Open Parser note\]\(<([^>]+)>\)", markdown)
    assert len(targets) == len(result.candidates)
    assert targets.count(encoded) == 1
    assert unquote(next(target for target in targets if target == encoded)) == special_relative
    assert special_relative not in markdown
    assert "| branch^note" not in markdown
    assert "[[" not in markdown


def test_selected_candidate_requires_separate_approval_and_preserves_core_lineage(
    root_dir: Path, tmp_path: Path
):
    pack_root, result, session = _execute(root_dir, tmp_path / "lineage")
    selected_candidate = result.candidates[0]
    ledger = _selected_ledger(session, selected_candidate.candidate_id)
    selected_state = ledger.effective_states()[0]
    assert selected_state.state is EffectiveCandidateState.SELECTED
    assert selected_state.decision is CandidateDecisionState.SELECTED

    with pytest.raises(ValueError, match="VersionedPatternAssessment lineage"):
        require_pattern_assessment_lineage(selected_state)
    with pytest.raises(ValueError, match="local-analysis approval"):
        permissions = ApprovalPermissions()
        receipt = approve_selected_candidates(
            ledger,
            result.clusters,
            permissions=permissions,
            approved_at="2026-07-18T10:04:00Z",
        )[0]
        approval = receipt.corpus_approval
        cluster = next(
            item for item in result.clusters if selected_candidate.candidate_id in item.candidate_ids
        )
        freeze_approved_synthetic_candidates(
            result.pack,
            result.candidates,
            cluster,
            receipt,
            adapter_version=result.scan_run.adapter_version,
        )

    permissions = ApprovalPermissions(approved_for_local_analysis=True)
    receipts = approve_selected_candidates(
        ledger,
        result.clusters,
        permissions=permissions,
        approved_at="2026-07-18T10:04:00Z",
    )
    assert len(receipts) == 1
    receipt = receipts[0]
    approval = receipt.corpus_approval
    assert receipt.verify_hash() is True
    assert receipt.review_session_id == session.review_session_id
    assert receipt.review_ledger_hash == ledger.ledger_hash
    assert QUESTION not in json.dumps(receipt.to_dict(), sort_keys=True)
    tampered_receipt = replace(
        receipt,
        review_ledger_hash="sha256:" + "0" * 64,
    )
    assert tampered_receipt.verify_hash() is False
    assert approval.approved_candidate_ids == (selected_candidate.candidate_id,)
    assert approval.permissions.approved_for_local_analysis is True
    assert approval.permissions.approved_for_model_processing is False
    assert approval.permissions.approved_for_public_demo is False
    assert approval.permissions.approved_for_repository is False

    cluster = next(item for item in result.clusters if item.cluster_id == approval.candidate_cluster_id)
    with pytest.raises(ValueError, match="receipt hash"):
        freeze_approved_synthetic_candidates(
            result.pack,
            result.candidates,
            cluster,
            tampered_receipt,
            adapter_version=result.scan_run.adapter_version,
        )
    frozen = freeze_approved_synthetic_candidates(
        result.pack,
        result.candidates,
        cluster,
        receipt,
        adapter_version=result.scan_run.adapter_version,
    )
    assert frozen.verify_hash() is True
    assert frozen.corpus_approval_id == approval.approval_id
    assert len(frozen.records) == 1
    assert frozen.records[0]["candidate_id"] == selected_candidate.candidate_id
    assert frozen.records[0]["candidate_cluster_id"] == cluster.cluster_id
    assert frozen.records[0]["corpus_approval_id"] == approval.approval_id
    assert frozen.records[0]["review_approval_receipt_id"] == receipt.receipt_id
    assert frozen.records[0]["review_approval_receipt_hash"] == receipt.receipt_hash
    assert frozen.records[0]["review_session_id"] == session.review_session_id
    assert frozen.records[0]["review_ledger_hash"] == ledger.ledger_hash
    assert "workflow_candidate" not in frozen.to_dict()

    locator = _reader_locator(pack_root)
    links = tuple(
        resolve_candidate_note(
            candidate,
            result.pack,
            locator,
            pack_root=pack_root,
        )
        for candidate in result.candidates
    )
    lineage_before_render = (
        session.to_dict(),
        ledger.to_dict(),
        receipt.to_dict(),
        approval.to_dict(),
        frozen.to_dict(),
    )
    question_projection = render_candidate_review_markdown(
        session,
        result.candidates,
        ledger.effective_states(),
        links,
        ledger_hash=ledger.ledger_hash,
        display_question=QUESTION,
    )
    alternate_projection = render_candidate_review_markdown(
        session,
        result.candidates,
        ledger.effective_states(),
        links,
        ledger_hash=ledger.ledger_hash,
        display_question=ALTERNATE_DISPLAY_QUESTION,
    )
    assert question_projection != alternate_projection
    assert QUESTION in question_projection
    assert ALTERNATE_DISPLAY_QUESTION in alternate_projection
    assert lineage_before_render == (
        session.to_dict(),
        ledger.to_dict(),
        receipt.to_dict(),
        approval.to_dict(),
        frozen.to_dict(),
    )
    audit_serialization = json.dumps(lineage_before_render, sort_keys=True)
    assert "question_hash" not in audit_serialization
    for display_text in (QUESTION, ALTERNATE_DISPLAY_QUESTION):
        assert display_text not in audit_serialization
        assert hashlib.sha256(display_text.encode("utf-8")).hexdigest() not in (
            audit_serialization
        )
    for conversation in result.pack.conversations:
        assert conversation.source_identity is not None
        assert conversation.source_identity.conversation_id not in audit_serialization

    receipt_before_correction = receipt.to_dict()
    frozen_before_correction = frozen.to_dict()
    reopened = ledger.append(
        candidate_id=selected_candidate.candidate_id,
        action="reopen",
        recorded_at="2026-07-18T10:05:00Z",
        human_rationale="Synthetic selection requires correction.",
    )
    with pytest.raises(ValueError, match="explicitly selected"):
        approve_selected_candidates(
            reopened,
            result.clusters,
            permissions=permissions,
            approved_at="2026-07-18T10:06:00Z",
        )
    corrected = reopened.append(
        candidate_id=selected_candidate.candidate_id,
        action="classify",
        classification="partially_relevant",
        recorded_at="2026-07-18T10:06:00Z",
        human_rationale="Synthetic relevance was narrowed after reopening.",
    ).append(
        candidate_id=selected_candidate.candidate_id,
        action="select",
        recorded_at="2026-07-18T10:07:00Z",
    )
    corrected_receipt = approve_selected_candidates(
        corrected,
        result.clusters,
        permissions=permissions,
        approved_at="2026-07-18T10:08:00Z",
    )[0]
    corrected_approval = corrected_receipt.corpus_approval
    corrected_frozen = freeze_approved_synthetic_candidates(
        result.pack,
        result.candidates,
        cluster,
        corrected_receipt,
        adapter_version=result.scan_run.adapter_version,
    )
    assert receipt.to_dict() == receipt_before_correction
    assert frozen.to_dict() == frozen_before_correction
    assert corrected_receipt.review_ledger_hash == corrected.ledger_hash
    assert corrected_receipt.receipt_id != receipt.receipt_id
    assert corrected_receipt.receipt_hash != receipt.receipt_hash
    assert corrected_approval.approval_id != approval.approval_id
    assert corrected_frozen.slice_id != frozen.slice_id
    assert corrected_frozen.slice_hash != frozen.slice_hash

    repeat_ledger = _selected_ledger(session, selected_candidate.candidate_id)
    repeat_receipt = approve_selected_candidates(
        repeat_ledger,
        result.clusters,
        permissions=permissions,
        approved_at="2026-07-18T10:04:00Z",
    )[0]
    repeat_frozen = freeze_approved_synthetic_candidates(
        result.pack,
        result.candidates,
        cluster,
        repeat_receipt,
        adapter_version=result.scan_run.adapter_version,
    )
    assert repeat_ledger == ledger
    assert repeat_receipt == receipt
    assert repeat_frozen == frozen
