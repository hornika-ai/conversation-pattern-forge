"""Corpus approval with four independent, deny-by-default permissions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from conversation_pattern_forge.atlas.clusters import CandidateCluster
from conversation_pattern_forge.discovery.drilldown import DrillDownState
from conversation_pattern_forge.serialization import canonical_hash

APPROVAL_DIMENSIONS = (
    "approved_for_local_analysis",
    "approved_for_model_processing",
    "approved_for_public_demo",
    "approved_for_repository",
)


@dataclass(frozen=True, slots=True)
class ApprovalPermissions:
    approved_for_local_analysis: bool = False
    approved_for_model_processing: bool = False
    approved_for_public_demo: bool = False
    approved_for_repository: bool = False

    def to_dict(self) -> dict[str, bool]:
        return {dimension: getattr(self, dimension) for dimension in APPROVAL_DIMENSIONS}


@dataclass(frozen=True, slots=True)
class CorpusApproval:
    approval_id: str
    candidate_cluster_id: str
    approved_candidate_ids: tuple[str, ...]
    permissions: ApprovalPermissions
    approved_at: str
    approval_hash: str

    def to_dict(self, *, include_hash: bool = True) -> dict[str, Any]:
        value = {
            "approval_id": self.approval_id,
            "candidate_cluster_id": self.candidate_cluster_id,
            "approved_candidate_ids": list(self.approved_candidate_ids),
            "permissions": self.permissions.to_dict(),
            "approved_at": self.approved_at,
        }
        if include_hash:
            value["approval_hash"] = self.approval_hash
        return value


def approve_synthetic_cluster(
    cluster: CandidateCluster,
    drill_down: DrillDownState,
    *,
    approved_at: str,
) -> CorpusApproval:
    if drill_down.candidate_cluster_id != cluster.cluster_id or drill_down.status != "ready_for_approval":
        raise ValueError("cluster must complete human drill-down before approval")
    ordered_ids = tuple(sorted(cluster.candidate_ids))
    permissions = ApprovalPermissions(
        approved_for_local_analysis=True,
        approved_for_model_processing=False,
        approved_for_public_demo=True,
        approved_for_repository=True,
    )
    base = {
        "approval_id": "approval-synthetic-five-v1",
        "candidate_cluster_id": cluster.cluster_id,
        "approved_candidate_ids": list(ordered_ids),
        "permissions": permissions.to_dict(),
        "approved_at": approved_at,
    }
    return CorpusApproval(
        approval_id=base["approval_id"],
        candidate_cluster_id=cluster.cluster_id,
        approved_candidate_ids=ordered_ids,
        permissions=permissions,
        approved_at=approved_at,
        approval_hash=canonical_hash(base),
    )
