"""Serializable state for human inspection of an exploratory cluster."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from conversation_pattern_forge.atlas.clusters import CandidateCluster


HUMAN_INSPECTION_REQUIRED_BEFORE_APPROVAL = True
COMPONENT_STATUS = "implemented_first_milestone"


@dataclass(frozen=True, slots=True)
class DrillDownState:
    drill_down_id: str
    candidate_cluster_id: str
    ordered_candidate_ids: tuple[str, ...]
    inspected_candidate_ids: tuple[str, ...]
    selected_candidate_id: str | None
    tie_breaker: str
    status: str

    def __post_init__(self) -> None:
        if not set(self.inspected_candidate_ids).issubset(self.ordered_candidate_ids):
            raise ValueError("inspected candidates must belong to the drill-down order")
        if self.status == "ready_for_approval" and set(self.inspected_candidate_ids) != set(self.ordered_candidate_ids):
            raise ValueError("all candidates must be inspected before approval")

    def to_dict(self) -> dict[str, Any]:
        return {
            "drill_down_id": self.drill_down_id,
            "candidate_cluster_id": self.candidate_cluster_id,
            "ordered_candidate_ids": list(self.ordered_candidate_ids),
            "inspected_candidate_ids": list(self.inspected_candidate_ids),
            "selected_candidate_id": self.selected_candidate_id,
            "tie_breaker": self.tie_breaker,
            "status": self.status,
        }


def inspected_state(cluster: CandidateCluster, *, tie_breaker: str) -> DrillDownState:
    ordered = tuple(sorted(cluster.candidate_ids))
    return DrillDownState(
        drill_down_id=f"drill-down-{cluster.cluster_id}",
        candidate_cluster_id=cluster.cluster_id,
        ordered_candidate_ids=ordered,
        inspected_candidate_ids=ordered,
        selected_candidate_id=ordered[0],
        tie_breaker=tie_breaker,
        status="ready_for_approval",
    )


def inspection_required_state(
    cluster: CandidateCluster,
    *,
    tie_breaker: str,
) -> DrillDownState:
    """Initialize progressive human review without inferring inspection."""
    ordered = cluster.candidate_ids
    return DrillDownState(
        drill_down_id=f"drill-down-{cluster.cluster_id}",
        candidate_cluster_id=cluster.cluster_id,
        ordered_candidate_ids=ordered,
        inspected_candidate_ids=(),
        selected_candidate_id=None,
        tie_breaker=tie_breaker,
        status="inspection_required",
    )
