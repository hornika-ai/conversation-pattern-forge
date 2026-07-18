"""Explicit bridge from selected Atlas candidates to the existing Core boundary."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from conversation_pattern_forge.atlas.candidates import ConversationCandidate
from conversation_pattern_forge.atlas.clusters import CandidateCluster
from conversation_pattern_forge.corpus.models import CorpusPack
from conversation_pattern_forge.discovery.corpus_approval import (
    ApprovalPermissions,
    CorpusApproval,
)
from conversation_pattern_forge.privacy.frozen_slice import FrozenEvidenceSlice
from conversation_pattern_forge.review.candidate_review import (
    CandidateReviewLedger,
    EffectiveCandidateState,
)
from conversation_pattern_forge.serialization import canonical_hash


BRIDGE_VERSION = "selected-candidate-to-corpus-approval/1.1.0"
RECEIPT_VERSION = "review-approval-receipt/1.0.0"


def _is_namespaced_sha256(value: object) -> bool:
    if not isinstance(value, str) or not value.startswith("sha256:"):
        return False
    digest = value.removeprefix("sha256:")
    return len(digest) == 64 and all(
        character in "0123456789abcdef" for character in digest
    )


@dataclass(frozen=True, slots=True)
class ReviewApprovalReceipt:
    """Explicitly bind one immutable CorpusApproval to its reviewed ledger."""

    receipt_id: str
    review_session_id: str
    review_ledger_hash: str
    corpus_approval: CorpusApproval
    receipt_hash: str
    bridge_version: str = BRIDGE_VERSION
    receipt_version: str = RECEIPT_VERSION

    def __post_init__(self) -> None:
        if not self.receipt_id or not self.review_session_id:
            raise ValueError("review approval receipt identity is required")
        if not _is_namespaced_sha256(self.review_ledger_hash):
            raise ValueError("review approval receipt requires a ledger hash")
        if not _is_namespaced_sha256(self.receipt_hash):
            raise ValueError("review approval receipt requires a receipt hash")
        if self.bridge_version != BRIDGE_VERSION or self.receipt_version != RECEIPT_VERSION:
            raise ValueError("unsupported review approval receipt version")
        if self.corpus_approval.approval_hash != canonical_hash(
            self.corpus_approval.to_dict(include_hash=False)
        ):
            raise ValueError("review approval receipt contains an invalid CorpusApproval")

    def hash_payload(self) -> dict[str, Any]:
        return {
            "receipt_id": self.receipt_id,
            "review_session_id": self.review_session_id,
            "review_ledger_hash": self.review_ledger_hash,
            "corpus_approval": self.corpus_approval.to_dict(),
            "bridge_version": self.bridge_version,
            "receipt_version": self.receipt_version,
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self.hash_payload(), "receipt_hash": self.receipt_hash}

    def verify_hash(self) -> bool:
        return self.receipt_hash == canonical_hash(self.hash_payload())

    @classmethod
    def create(
        cls,
        *,
        review_session_id: str,
        review_ledger_hash: str,
        corpus_approval: CorpusApproval,
    ) -> "ReviewApprovalReceipt":
        seed = {
            "review_session_id": review_session_id,
            "review_ledger_hash": review_ledger_hash,
            "corpus_approval_hash": corpus_approval.approval_hash,
            "bridge_version": BRIDGE_VERSION,
            "receipt_version": RECEIPT_VERSION,
        }
        receipt_id = (
            "review-approval-receipt-"
            + canonical_hash(seed).removeprefix("sha256:")[:20]
        )
        provisional = cls(
            receipt_id=receipt_id,
            review_session_id=review_session_id,
            review_ledger_hash=review_ledger_hash,
            corpus_approval=corpus_approval,
            receipt_hash="sha256:" + "0" * 64,
        )
        return cls(
            receipt_id=receipt_id,
            review_session_id=review_session_id,
            review_ledger_hash=review_ledger_hash,
            corpus_approval=corpus_approval,
            receipt_hash=canonical_hash(provisional.hash_payload()),
        )


def approve_selected_candidates(
    ledger: CandidateReviewLedger,
    clusters: tuple[CandidateCluster, ...],
    *,
    permissions: ApprovalPermissions,
    approved_at: str,
) -> tuple[ReviewApprovalReceipt, ...]:
    """Perform a separate explicit approval action after candidate selection."""
    if not approved_at:
        raise ValueError("CorpusApproval requires an explicit approval timestamp")
    selected = {
        item.candidate_id
        for item in ledger.effective_states()
        if item.state is EffectiveCandidateState.SELECTED
    }
    if not selected:
        raise ValueError("CorpusApproval requires at least one explicitly selected candidate")
    membership: dict[str, list[CandidateCluster]] = {
        candidate_id: [] for candidate_id in selected
    }
    for cluster in clusters:
        for candidate_id in selected.intersection(cluster.candidate_ids):
            membership[candidate_id].append(cluster)
    if any(len(matches) != 1 for matches in membership.values()):
        raise ValueError("every selected candidate must belong to exactly one Atlas cluster")

    session_order = {
        candidate_id: position
        for position, candidate_id in enumerate(ledger.session.ordered_candidate_ids)
    }
    receipts: list[ReviewApprovalReceipt] = []
    for cluster in clusters:
        approved_ids = tuple(
            sorted(selected.intersection(cluster.candidate_ids), key=session_order.__getitem__)
        )
        if not approved_ids:
            continue
        identity_seed = {
            "review_session_id": ledger.session.review_session_id,
            "review_ledger_hash": ledger.ledger_hash,
            "candidate_cluster_id": cluster.cluster_id,
            "approved_candidate_ids": list(approved_ids),
            "permissions": permissions.to_dict(),
            "approved_at": approved_at,
            "bridge_version": BRIDGE_VERSION,
        }
        approval_id = (
            "approval-review-"
            + canonical_hash(identity_seed).removeprefix("sha256:")[:20]
        )
        base = {
            "approval_id": approval_id,
            "candidate_cluster_id": cluster.cluster_id,
            "approved_candidate_ids": list(approved_ids),
            "permissions": permissions.to_dict(),
            "approved_at": approved_at,
        }
        approval = CorpusApproval(
            approval_id=approval_id,
            candidate_cluster_id=cluster.cluster_id,
            approved_candidate_ids=approved_ids,
            permissions=permissions,
            approved_at=approved_at,
            approval_hash=canonical_hash(base),
        )
        receipts.append(
            ReviewApprovalReceipt.create(
                review_session_id=ledger.session.review_session_id,
                review_ledger_hash=ledger.ledger_hash,
                corpus_approval=approval,
            )
        )
    return tuple(receipts)


def freeze_approved_synthetic_candidates(
    pack: CorpusPack,
    candidates: tuple[ConversationCandidate, ...],
    cluster: CandidateCluster,
    receipt: ReviewApprovalReceipt,
    *,
    adapter_version: str,
) -> FrozenEvidenceSlice:
    """Freeze approved synthetic evidence without using the Parser Markdown projection."""
    if not receipt.verify_hash():
        raise ValueError("review approval receipt hash is invalid")
    approval = receipt.corpus_approval
    if pack.source_class != "synthetic":
        raise ValueError("the public review bridge accepts synthetic corpus packs only")
    if not approval.permissions.approved_for_local_analysis:
        raise ValueError("FrozenEvidenceSlice requires local-analysis approval")
    if approval.approval_hash != canonical_hash(approval.to_dict(include_hash=False)):
        raise ValueError("CorpusApproval hash is invalid")
    if approval.candidate_cluster_id != cluster.cluster_id:
        raise ValueError("CorpusApproval must target the supplied Atlas cluster")
    if not set(approval.approved_candidate_ids).issubset(cluster.candidate_ids):
        raise ValueError("approved candidates must belong to the approved Atlas cluster")

    candidates_by_id = {item.candidate_id: item for item in candidates}
    conversations_by_id = {item.conversation_id: item for item in pack.conversations}
    records = []
    for candidate_id in approval.approved_candidate_ids:
        try:
            candidate = candidates_by_id[candidate_id]
        except KeyError as error:
            raise ValueError("CorpusApproval references an unknown candidate") from error
        corpus_id = candidate.corpus_conversation_id or candidate.pseudonymous_conversation_id
        try:
            conversation = conversations_by_id[corpus_id]
        except KeyError as error:
            raise ValueError("approved candidate has no normalized corpus conversation") from error
        record_without_hash = {
            "pseudonymous_conversation_id": conversation.conversation_id,
            "source_class": "synthetic",
            "candidate_id": candidate.candidate_id,
            "candidate_hash": candidate.candidate_hash,
            "candidate_cluster_id": cluster.cluster_id,
            "corpus_approval_id": approval.approval_id,
            "review_approval_receipt_id": receipt.receipt_id,
            "review_approval_receipt_hash": receipt.receipt_hash,
            "review_session_id": receipt.review_session_id,
            "review_ledger_hash": receipt.review_ledger_hash,
            "evidence_refs": list(candidate.evidence_refs),
            "messages": [message.to_dict() for message in conversation.messages],
            "provenance_statement": (
                "Synthetic fixture evidence frozen after explicit candidate review and CorpusApproval; "
                "not personal data or a live provider response."
            ),
        }
        records.append(
            {**record_without_hash, "record_hash": canonical_hash(record_without_hash)}
        )
    slice_seed = {
        "source_pack_hash": pack.source_hash,
        "corpus_approval_id": approval.approval_id,
        "review_approval_receipt_id": receipt.receipt_id,
        "review_approval_receipt_hash": receipt.receipt_hash,
        "candidate_ids": list(approval.approved_candidate_ids),
        "bridge_version": BRIDGE_VERSION,
    }
    slice_id = (
        "frozen-review-"
        + canonical_hash(slice_seed).removeprefix("sha256:")[:20]
    )
    base = {
        "slice_id": slice_id,
        "version": 1,
        "source_pack_hash": pack.source_hash,
        "adapter_version": adapter_version,
        "redaction_version": "not_applicable_synthetic_review_v1",
        "corpus_approval_id": approval.approval_id,
        "records": records,
    }
    return FrozenEvidenceSlice(
        slice_id=slice_id,
        version=1,
        source_pack_hash=pack.source_hash,
        adapter_version=adapter_version,
        redaction_version=base["redaction_version"],
        corpus_approval_id=approval.approval_id,
        records=tuple(records),
        slice_hash=canonical_hash(base),
    )
