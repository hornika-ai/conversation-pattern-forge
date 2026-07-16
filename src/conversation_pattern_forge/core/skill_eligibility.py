"""Minimal deterministic gate for future SkillEligibilityCheck objects."""


def skill_is_eligible(*, workflow_approved: bool, criteria: dict[str, bool]) -> bool:
    return workflow_approved and bool(criteria) and all(criteria.values())
