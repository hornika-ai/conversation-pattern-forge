"""Reproducible synthetic FrozenEvidenceSlice with explicit lineage."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from conversation_pattern_forge.atlas.candidates import ConversationCandidate
from conversation_pattern_forge.atlas.index import SyntheticConversation
from conversation_pattern_forge.discovery.corpus_approval import CorpusApproval
from conversation_pattern_forge.corpus.models import CorpusPack
from conversation_pattern_forge.discovery.corpus_analysis_approval import CorpusAnalysisApproval
from conversation_pattern_forge.serialization import canonical_hash


RUNTIME_INPUT_CONTRACT = "frozen_evidence_slice.schema.json"
LEGACY_NAMES = ("parser_slice", "evidence_slice")
RAW_PACK_IS_RUNTIME_INPUT = False
COMPONENT_STATUS = "implemented_synthetic_first_milestone"


@dataclass(frozen=True, slots=True)
class FrozenEvidenceSlice:
    slice_id: str
    version: int
    source_pack_hash: str
    adapter_version: str
    redaction_version: str
    corpus_approval_id: str
    records: tuple[dict[str, Any], ...]
    slice_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "slice_id": self.slice_id,
            "version": self.version,
            "source_pack_hash": self.source_pack_hash,
            "adapter_version": self.adapter_version,
            "redaction_version": self.redaction_version,
            "corpus_approval_id": self.corpus_approval_id,
            "records": list(self.records),
            "slice_hash": self.slice_hash,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "FrozenEvidenceSlice":
        return cls(
            slice_id=value["slice_id"],
            version=value["version"],
            source_pack_hash=value["source_pack_hash"],
            adapter_version=value["adapter_version"],
            redaction_version=value["redaction_version"],
            corpus_approval_id=value["corpus_approval_id"],
            records=tuple(value["records"]),
            slice_hash=value["slice_hash"],
        )

    def verify_hash(self) -> bool:
        value = self.to_dict()
        actual = value.pop("slice_hash")
        return actual == canonical_hash(value)


def freeze_synthetic_slice(
    conversations: tuple[SyntheticConversation, ...],
    candidates: tuple[ConversationCandidate, ...],
    approval: CorpusApproval,
    *,
    source_pack_hash: str,
    adapter_version: str,
) -> FrozenEvidenceSlice:
    candidates_by_conversation = {
        candidate.pseudonymous_conversation_id: candidate for candidate in candidates
    }
    approved = set(approval.approved_candidate_ids)
    records: list[dict[str, Any]] = []
    for conversation in sorted(conversations, key=lambda item: item.conversation_id):
        candidate = candidates_by_conversation[conversation.conversation_id]
        if candidate.candidate_id not in approved:
            continue
        record_without_hash = {
            "pseudonymous_conversation_id": conversation.conversation_id,
            "fixture_version": conversation.fixture_version,
            "source_class": "synthetic",
            "candidate_id": candidate.candidate_id,
            "candidate_hash": candidate.candidate_hash,
            "candidate_cluster_id": approval.candidate_cluster_id,
            "corpus_approval_id": approval.approval_id,
            "evidence_refs": list(candidate.evidence_refs),
            "messages": [message.to_dict() for message in conversation.messages],
            "provenance_statement": "Synthetic fixture; not personal data, anonymized data, an OpenAI response, or a live replay.",
        }
        records.append({**record_without_hash, "record_hash": canonical_hash(record_without_hash)})
    base = {
        "slice_id": "frozen-synthetic-five-v1",
        "version": 1,
        "source_pack_hash": source_pack_hash,
        "adapter_version": adapter_version,
        "redaction_version": "not_applicable_synthetic_v1",
        "corpus_approval_id": approval.approval_id,
        "records": records,
    }
    return FrozenEvidenceSlice(
        slice_id=base["slice_id"],
        version=1,
        source_pack_hash=source_pack_hash,
        adapter_version=adapter_version,
        redaction_version=base["redaction_version"],
        corpus_approval_id=approval.approval_id,
        records=tuple(records),
        slice_hash=canonical_hash(base),
    )


def freeze_approved_corpus(
    pack: CorpusPack,
    approval: CorpusAnalysisApproval,
    *,
    adapter_version: str,
    redaction_version: str,
) -> FrozenEvidenceSlice:
    """Freeze every approved synthetic conversation without a candidate gate."""
    if not approval.verify_hash():
        raise ValueError("corpus analysis approval hash mismatch")
    approval.verify_pack(pack)
    records: list[dict[str, Any]] = []
    for conversation in sorted(pack.conversations, key=lambda item: item.conversation_id):
        record_without_hash = {
            "pseudonymous_conversation_id": conversation.conversation_id,
            "source_class": conversation.source_class,
            "corpus_analysis_approval_id": approval.approval_id,
            "messages": [message.to_dict() for message in conversation.messages],
            "evidence_refs": [message.evidence_ref for message in conversation.messages],
            "provenance_statement": (
                "Synthetic public corpus approved for deterministic local analysis; "
                "not personal data or a provider response."
            ),
        }
        records.append(
            {
                **record_without_hash,
                "record_hash": canonical_hash(record_without_hash),
            }
        )
    identity_seed = {
        "pack_id": pack.pack_id,
        "pack_source_hash": pack.source_hash,
        "corpus_content_hash": pack.content_hash,
        "approval_id": approval.approval_id,
        "approval_hash": approval.approval_hash,
        "adapter_version": adapter_version,
        "redaction_version": redaction_version,
    }
    slice_id = f"frozen-corpus-{canonical_hash(identity_seed).removeprefix('sha256:')[:16]}"
    base = {
        "slice_id": slice_id,
        "version": 1,
        "source_pack_hash": pack.source_hash,
        "adapter_version": adapter_version,
        "redaction_version": redaction_version,
        "corpus_approval_id": approval.approval_id,
        "records": records,
    }
    return FrozenEvidenceSlice(
        slice_id=slice_id,
        version=1,
        source_pack_hash=pack.source_hash,
        adapter_version=adapter_version,
        redaction_version=redaction_version,
        corpus_approval_id=approval.approval_id,
        records=tuple(records),
        slice_hash=canonical_hash(base),
    )
