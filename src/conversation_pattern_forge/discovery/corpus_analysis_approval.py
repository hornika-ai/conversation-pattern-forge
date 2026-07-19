"""Explicit approval for deterministic analysis of one complete synthetic corpus."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from conversation_pattern_forge.corpus.models import CorpusPack
from conversation_pattern_forge.discovery.corpus_approval import ApprovalPermissions
from conversation_pattern_forge.serialization import canonical_hash


CONTRACT_VERSION = "corpus-analysis-approval/1.0.0"
ANALYSIS_SCOPE = "all_conversations"


@dataclass(frozen=True, slots=True)
class CorpusAnalysisApproval:
    approval_id: str
    pack_id: str
    pack_source_hash: str
    corpus_content_hash: str
    source_class: str
    scope: Literal["all_conversations"]
    permissions: ApprovalPermissions
    approved_at: str
    approval_hash: str
    contract_version: str = CONTRACT_VERSION

    def __post_init__(self) -> None:
        if self.scope != ANALYSIS_SCOPE:
            raise ValueError("corpus analysis approval scope must be all_conversations")
        if self.source_class != "synthetic":
            raise ValueError("public corpus analysis approval requires synthetic source_class")
        if not self.permissions.approved_for_local_analysis:
            raise ValueError("local analysis approval is required")
        if any(
            (
                self.permissions.approved_for_model_processing,
                self.permissions.approved_for_public_demo,
                self.permissions.approved_for_repository,
            )
        ):
            raise ValueError("corpus-wide public approval is deny-by-default beyond local analysis")
        if self.contract_version != CONTRACT_VERSION:
            raise ValueError("unsupported corpus analysis approval contract version")
        try:
            datetime.fromisoformat(self.approved_at.replace("Z", "+00:00"))
        except (AttributeError, ValueError) as error:
            raise ValueError("approved_at must be an ISO-8601 timestamp") from error
        if not self.verify_hash():
            raise ValueError("corpus analysis approval hash mismatch")

    def to_dict(self, *, include_hash: bool = True) -> dict[str, Any]:
        value = {
            "approval_id": self.approval_id,
            "pack_id": self.pack_id,
            "pack_source_hash": self.pack_source_hash,
            "corpus_content_hash": self.corpus_content_hash,
            "source_class": self.source_class,
            "scope": self.scope,
            "permissions": self.permissions.to_dict(),
            "approved_at": self.approved_at,
            "contract_version": self.contract_version,
        }
        if include_hash:
            value["approval_hash"] = self.approval_hash
        return value

    def verify_hash(self) -> bool:
        return self.approval_hash == canonical_hash(self.to_dict(include_hash=False))

    def verify_pack(self, pack: CorpusPack) -> None:
        if (
            self.pack_id != pack.pack_id
            or self.pack_source_hash != pack.source_hash
            or self.corpus_content_hash != pack.content_hash
            or self.source_class != pack.source_class
        ):
            raise ValueError("corpus analysis approval does not match the corpus pack")


def approve_complete_synthetic_corpus(
    pack: CorpusPack,
    *,
    approved_at: str,
) -> CorpusAnalysisApproval:
    if pack.source_class != "synthetic":
        raise ValueError("public corpus-wide analysis accepts only synthetic packs")
    permissions = ApprovalPermissions(approved_for_local_analysis=True)
    identity_seed = {
        "pack_id": pack.pack_id,
        "pack_source_hash": pack.source_hash,
        "corpus_content_hash": pack.content_hash,
        "source_class": pack.source_class,
        "scope": ANALYSIS_SCOPE,
        "approved_at": approved_at,
        "contract_version": CONTRACT_VERSION,
    }
    approval_id = (
        "corpus-analysis-approval-"
        + canonical_hash(identity_seed).removeprefix("sha256:")[:16]
    )
    base = {
        "approval_id": approval_id,
        "pack_id": pack.pack_id,
        "pack_source_hash": pack.source_hash,
        "corpus_content_hash": pack.content_hash,
        "source_class": pack.source_class,
        "scope": ANALYSIS_SCOPE,
        "permissions": permissions.to_dict(),
        "approved_at": approved_at,
        "contract_version": CONTRACT_VERSION,
    }
    return CorpusAnalysisApproval(
        approval_id=approval_id,
        pack_id=pack.pack_id,
        pack_source_hash=pack.source_hash,
        corpus_content_hash=pack.content_hash,
        source_class=pack.source_class,
        scope=ANALYSIS_SCOPE,
        permissions=permissions,
        approved_at=approved_at,
        approval_hash=canonical_hash(base),
    )
