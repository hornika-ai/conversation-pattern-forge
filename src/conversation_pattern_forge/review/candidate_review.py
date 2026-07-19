"""Append-only human review contracts for Atlas conversation candidates."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from conversation_pattern_forge.serialization import canonical_hash


REVIEW_CONTRACT_VERSION = "candidate-review/1.0.0"
GENESIS_DOMAIN = "cpf-candidate-review-genesis/1.0.0"
HUMAN_RATIONALE_MAX_CHARS = 500


def _is_namespaced_sha256(value: object) -> bool:
    if not isinstance(value, str):
        return False
    prefix = "sha256:"
    digest = value.removeprefix(prefix)
    return (
        value.startswith(prefix)
        and len(digest) == 64
        and all(character in "0123456789abcdef" for character in digest)
    )


def validate_human_rationale(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError("human rationale must be non-blank when provided")
    if len(value) > HUMAN_RATIONALE_MAX_CHARS:
        raise ValueError(
            f"human rationale must not exceed {HUMAN_RATIONALE_MAX_CHARS} characters"
        )
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise ValueError("human rationale must not contain control characters")
    return value


class CandidateReviewAction(StrEnum):
    INSPECT = "inspect"
    CLASSIFY = "classify"
    SELECT = "select"
    REJECT = "reject"
    REOPEN = "reopen"


class ReviewClassification(StrEnum):
    RELEVANT = "relevant"
    PARTIALLY_RELEVANT = "partially_relevant"
    NOT_RELEVANT = "not_relevant"
    FALSE_POSITIVE = "false_positive"


class EffectiveCandidateState(StrEnum):
    DISCOVERED = "discovered"
    INSPECTED = "inspected"
    CLASSIFIED = "classified"
    SELECTED = "selected"
    REJECTED = "rejected"


class CandidateDecisionState(StrEnum):
    UNDECIDED = "undecided"
    SELECTED = "selected"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class ReviewSession:
    """Immutable scope tying review aliases to one immutable scan result."""

    review_session_id: str
    scan_run_id: str
    scan_result_hash: str
    discovery_request_id: str
    ordered_candidate_ids: tuple[str, ...]
    created_at: str
    source_class: str = "synthetic"
    safe_demo_mode: bool = True
    contract_version: str = REVIEW_CONTRACT_VERSION

    def __post_init__(self) -> None:
        if (
            not self.review_session_id
            or not self.scan_run_id
            or not self.discovery_request_id
            or not self.created_at
        ):
            raise ValueError("review session identity and creation time are required")
        if not _is_namespaced_sha256(self.scan_result_hash):
            raise ValueError("review session requires a namespaced scan result hash")
        if not self.ordered_candidate_ids:
            raise ValueError("review session requires at least one candidate")
        if len(set(self.ordered_candidate_ids)) != len(self.ordered_candidate_ids):
            raise ValueError("review session candidate ids must be unique")
        if self.source_class != "synthetic" or not self.safe_demo_mode:
            raise ValueError("the public review contract is synthetic safe-demo only")
        if self.contract_version != REVIEW_CONTRACT_VERSION:
            raise ValueError("unsupported candidate review contract version")

    @classmethod
    def create(
        cls,
        *,
        scan_run_id: str,
        scan_result_hash: str,
        discovery_request_id: str,
        ordered_candidate_ids: tuple[str, ...],
        created_at: str,
    ) -> "ReviewSession":
        seed = {
            "scan_run_id": scan_run_id,
            "scan_result_hash": scan_result_hash,
            "discovery_request_id": discovery_request_id,
            "ordered_candidate_ids": list(ordered_candidate_ids),
            "created_at": created_at,
            "contract_version": REVIEW_CONTRACT_VERSION,
        }
        return cls(
            review_session_id=(
                "review-session-"
                + canonical_hash(seed).removeprefix("sha256:")[:20]
            ),
            scan_run_id=scan_run_id,
            scan_result_hash=scan_result_hash,
            discovery_request_id=discovery_request_id,
            ordered_candidate_ids=ordered_candidate_ids,
            created_at=created_at,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "review_session_id": self.review_session_id,
            "scan_run_id": self.scan_run_id,
            "scan_result_hash": self.scan_result_hash,
            "discovery_request_id": self.discovery_request_id,
            "ordered_candidate_ids": list(self.ordered_candidate_ids),
            "created_at": self.created_at,
            "source_class": self.source_class,
            "safe_demo_mode": self.safe_demo_mode,
            "contract_version": self.contract_version,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "ReviewSession":
        required = {
            "review_session_id",
            "scan_run_id",
            "scan_result_hash",
            "discovery_request_id",
            "ordered_candidate_ids",
            "created_at",
            "source_class",
            "safe_demo_mode",
            "contract_version",
        }
        if set(value) != required:
            raise ValueError("review session serialization has unexpected fields")
        return cls(
            **{
                **value,
                "ordered_candidate_ids": tuple(value["ordered_candidate_ids"]),
            }
        )


@dataclass(frozen=True, slots=True)
class CandidateReviewEvent:
    """One hash-chained human event; earlier events are never rewritten."""

    event_id: str
    review_session_id: str
    sequence: int
    candidate_id: str
    action: CandidateReviewAction
    classification: ReviewClassification | None
    recorded_at: str
    previous_event_hash: str
    event_hash: str
    human_rationale: str | None = None
    contract_version: str = REVIEW_CONTRACT_VERSION

    def __post_init__(self) -> None:
        if self.sequence < 1:
            raise ValueError("candidate review event sequence must start at one")
        if (
            not self.event_id
            or not self.review_session_id
            or not self.candidate_id
            or not self.recorded_at
        ):
            raise ValueError("candidate review event identity and time are required")
        if not isinstance(self.action, CandidateReviewAction):
            raise ValueError("candidate review event action must use the allowed vocabulary")
        if self.classification is not None and not isinstance(
            self.classification, ReviewClassification
        ):
            raise ValueError(
                "candidate review event classification must use the allowed vocabulary"
            )
        if not _is_namespaced_sha256(self.previous_event_hash):
            raise ValueError("candidate review event requires a previous hash")
        if not _is_namespaced_sha256(self.event_hash):
            raise ValueError("candidate review event requires an event hash")
        if self.action is CandidateReviewAction.CLASSIFY and self.classification is None:
            raise ValueError("classify events require an allowed classification")
        if self.action is not CandidateReviewAction.CLASSIFY and self.classification is not None:
            raise ValueError("only classify events may carry a classification")
        validate_human_rationale(self.human_rationale)
        if self.contract_version != REVIEW_CONTRACT_VERSION:
            raise ValueError("unsupported candidate review event contract version")

    def hash_payload(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "review_session_id": self.review_session_id,
            "sequence": self.sequence,
            "candidate_id": self.candidate_id,
            "action": self.action.value,
            "classification": self.classification.value if self.classification else None,
            "recorded_at": self.recorded_at,
            "previous_event_hash": self.previous_event_hash,
            "human_rationale": self.human_rationale,
            "contract_version": self.contract_version,
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self.hash_payload(), "event_hash": self.event_hash}

    def verify_hash(self) -> bool:
        return self.event_hash == canonical_hash(self.hash_payload())

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "CandidateReviewEvent":
        required = {
            "event_id",
            "review_session_id",
            "sequence",
            "candidate_id",
            "action",
            "classification",
            "recorded_at",
            "previous_event_hash",
            "event_hash",
            "human_rationale",
            "contract_version",
        }
        if set(value) != required:
            raise ValueError("candidate review event serialization has unexpected fields")
        try:
            action = CandidateReviewAction(value["action"])
            classification = (
                ReviewClassification(value["classification"])
                if value["classification"] is not None
                else None
            )
        except ValueError as error:
            raise ValueError("candidate review event uses an unknown vocabulary value") from error
        event = cls(
            **{
                **value,
                "action": action,
                "classification": classification,
            }
        )
        if not event.verify_hash():
            raise ValueError("candidate review event hash mismatch")
        return event

    @classmethod
    def create(
        cls,
        *,
        review_session_id: str,
        sequence: int,
        candidate_id: str,
        action: CandidateReviewAction,
        classification: ReviewClassification | None,
        recorded_at: str,
        previous_event_hash: str,
        human_rationale: str | None = None,
    ) -> "CandidateReviewEvent":
        identity_seed = {
            "review_session_id": review_session_id,
            "sequence": sequence,
            "candidate_id": candidate_id,
            "action": action.value,
            "classification": classification.value if classification else None,
            "recorded_at": recorded_at,
            "previous_event_hash": previous_event_hash,
            "human_rationale": validate_human_rationale(human_rationale),
            "contract_version": REVIEW_CONTRACT_VERSION,
        }
        event_id = (
            "candidate-review-event-"
            + canonical_hash(identity_seed).removeprefix("sha256:")[:20]
        )
        event = cls(
            event_id=event_id,
            review_session_id=review_session_id,
            sequence=sequence,
            candidate_id=candidate_id,
            action=action,
            classification=classification,
            recorded_at=recorded_at,
            previous_event_hash=previous_event_hash,
            event_hash="sha256:" + "0" * 64,
            human_rationale=human_rationale,
        )
        return cls(
            **{
                **event.hash_payload(),
                "action": action,
                "classification": classification,
                "event_hash": canonical_hash(event.hash_payload()),
            }
        )


@dataclass(frozen=True, slots=True)
class CandidateEffectiveReviewState:
    candidate_id: str
    state: EffectiveCandidateState
    inspected: bool
    classification: ReviewClassification | None
    decision: CandidateDecisionState
    latest_human_rationale: str | None
    latest_event_sequence: int | None
    event_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "state": self.state.value,
            "inspected": self.inspected,
            "classification": self.classification.value if self.classification else None,
            "decision": self.decision.value,
            "latest_human_rationale": self.latest_human_rationale,
            "latest_event_sequence": self.latest_event_sequence,
            "event_count": self.event_count,
        }


def _initial_state(candidate_id: str) -> CandidateEffectiveReviewState:
    return CandidateEffectiveReviewState(
        candidate_id=candidate_id,
        state=EffectiveCandidateState.DISCOVERED,
        inspected=False,
        classification=None,
        decision=CandidateDecisionState.UNDECIDED,
        latest_human_rationale=None,
        latest_event_sequence=None,
        event_count=0,
    )


def _apply_event(
    current: CandidateEffectiveReviewState,
    event: CandidateReviewEvent,
) -> CandidateEffectiveReviewState:
    if event.action is CandidateReviewAction.REOPEN:
        if current.state not in (
            EffectiveCandidateState.SELECTED,
            EffectiveCandidateState.REJECTED,
        ):
            raise ValueError("reopen requires a selected or rejected candidate")
        state = EffectiveCandidateState.CLASSIFIED
        classification = current.classification
        decision = CandidateDecisionState.UNDECIDED
    elif current.state in (
        EffectiveCandidateState.SELECTED,
        EffectiveCandidateState.REJECTED,
    ):
        raise ValueError("selected and rejected decisions require an explicit reopen")
    elif event.action is CandidateReviewAction.INSPECT:
        if current.state not in (
            EffectiveCandidateState.DISCOVERED,
            EffectiveCandidateState.INSPECTED,
        ):
            raise ValueError("inspection must precede classification")
        state = EffectiveCandidateState.INSPECTED
        classification = current.classification
        decision = current.decision
    elif event.action is CandidateReviewAction.CLASSIFY:
        if current.state not in (
            EffectiveCandidateState.INSPECTED,
            EffectiveCandidateState.CLASSIFIED,
        ):
            raise ValueError("candidate must be inspected before classification")
        state = EffectiveCandidateState.CLASSIFIED
        classification = event.classification
        decision = CandidateDecisionState.UNDECIDED
    elif event.action is CandidateReviewAction.SELECT:
        if current.state is not EffectiveCandidateState.CLASSIFIED:
            raise ValueError("candidate must be classified before selection")
        if current.classification not in (
            ReviewClassification.RELEVANT,
            ReviewClassification.PARTIALLY_RELEVANT,
        ):
            raise ValueError("only relevant or partially relevant candidates may be selected")
        state = EffectiveCandidateState.SELECTED
        classification = current.classification
        decision = CandidateDecisionState.SELECTED
    elif event.action is CandidateReviewAction.REJECT:
        if current.state is not EffectiveCandidateState.CLASSIFIED:
            raise ValueError("candidate must be classified before rejection")
        state = EffectiveCandidateState.REJECTED
        classification = current.classification
        decision = CandidateDecisionState.REJECTED
    else:
        raise ValueError("unsupported candidate review transition")
    return CandidateEffectiveReviewState(
        candidate_id=current.candidate_id,
        state=state,
        inspected=True,
        classification=classification,
        decision=decision,
        latest_human_rationale=(
            event.human_rationale
            if event.human_rationale is not None
            else current.latest_human_rationale
        ),
        latest_event_sequence=event.sequence,
        event_count=current.event_count + 1,
    )


def _replay(
    session: ReviewSession,
    events: tuple[CandidateReviewEvent, ...],
) -> tuple[CandidateEffectiveReviewState, ...]:
    states = {
        candidate_id: _initial_state(candidate_id)
        for candidate_id in session.ordered_candidate_ids
    }
    for event in events:
        if event.review_session_id != session.review_session_id:
            raise ValueError("candidate review event belongs to a different session")
        if event.candidate_id not in states:
            raise ValueError("unknown candidate in review event")
        states[event.candidate_id] = _apply_event(states[event.candidate_id], event)
    return tuple(states[candidate_id] for candidate_id in session.ordered_candidate_ids)


@dataclass(frozen=True, slots=True)
class CandidateReviewLedger:
    session: ReviewSession
    events: tuple[CandidateReviewEvent, ...] = ()

    @property
    def genesis_hash(self) -> str:
        return canonical_hash({"domain": GENESIS_DOMAIN, "review_session": self.session.to_dict()})

    @property
    def ledger_hash(self) -> str:
        return self.events[-1].event_hash if self.events else self.genesis_hash

    def verify_integrity(self) -> bool:
        previous_hash = self.genesis_hash
        for expected_sequence, event in enumerate(self.events, start=1):
            if event.sequence != expected_sequence:
                raise ValueError("candidate review ledger sequence is not contiguous")
            if event.previous_event_hash != previous_hash:
                raise ValueError("candidate review ledger hash chain is broken")
            if not event.verify_hash():
                raise ValueError("candidate review event hash mismatch")
            previous_hash = event.event_hash
        _replay(self.session, self.events)
        return True

    def effective_states(self) -> tuple[CandidateEffectiveReviewState, ...]:
        self.verify_integrity()
        return _replay(self.session, self.events)

    def to_dict(self) -> dict[str, Any]:
        self.verify_integrity()
        return {
            "session": self.session.to_dict(),
            "events": [event.to_dict() for event in self.events],
            "ledger_hash": self.ledger_hash,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "CandidateReviewLedger":
        if set(value) != {"session", "events", "ledger_hash"}:
            raise ValueError("candidate review ledger serialization has unexpected fields")
        session = ReviewSession.from_dict(value["session"])
        events = tuple(CandidateReviewEvent.from_dict(item) for item in value["events"])
        ledger = cls(session=session, events=events)
        ledger.verify_integrity()
        if value["ledger_hash"] != ledger.ledger_hash:
            raise ValueError("candidate review ledger declared hash mismatch")
        return ledger

    def append(
        self,
        *,
        candidate_id: str,
        action: CandidateReviewAction | str,
        recorded_at: str,
        classification: ReviewClassification | str | None = None,
        human_rationale: str | None = None,
    ) -> "CandidateReviewLedger":
        self.verify_integrity()
        if candidate_id not in self.session.ordered_candidate_ids:
            raise ValueError("unknown candidate in review event")
        try:
            normalized_action = CandidateReviewAction(action)
        except ValueError as error:
            raise ValueError("unknown candidate review action") from error
        try:
            normalized_classification = (
                ReviewClassification(classification) if classification is not None else None
            )
        except ValueError as error:
            raise ValueError("unknown candidate classification") from error
        event = CandidateReviewEvent.create(
            review_session_id=self.session.review_session_id,
            sequence=len(self.events) + 1,
            candidate_id=candidate_id,
            action=normalized_action,
            classification=normalized_classification,
            recorded_at=recorded_at,
            previous_event_hash=self.ledger_hash,
            human_rationale=human_rationale,
        )
        updated = CandidateReviewLedger(session=self.session, events=(*self.events, event))
        updated.verify_integrity()
        return updated
