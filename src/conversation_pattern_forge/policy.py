"""Deterministic downstream routing guards available in the scaffold."""

from dataclasses import dataclass

from .contracts import PrimaryRoute


@dataclass(frozen=True)
class RoutePermissions:
    workflow_candidate_allowed: bool
    skill_candidate_allowed: bool
    manual_review_required: bool


def route_permissions(route: PrimaryRoute | str, *, approved_workflow: bool = False, skill_eligible: bool = False) -> RoutePermissions:
    """Return strict downstream permissions for one primary route."""
    normalized = PrimaryRoute(route)
    if normalized is PrimaryRoute.WORKFLOW:
        return RoutePermissions(True, approved_workflow and skill_eligible, False)
    if normalized is PrimaryRoute.UNKNOWN:
        return RoutePermissions(False, False, True)
    return RoutePermissions(False, False, False)


def reclassification_invalidates_candidates(previous: PrimaryRoute | str, current: PrimaryRoute | str) -> bool:
    """A workflow reclassified to another route invalidates downstream candidates."""
    return PrimaryRoute(previous) is PrimaryRoute.WORKFLOW and PrimaryRoute(current) is not PrimaryRoute.WORKFLOW
