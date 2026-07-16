"""Append-only ReviewDecision boundary."""


def append_decision(existing: tuple[dict[str, object], ...], decision: dict[str, object]) -> tuple[dict[str, object], ...]:
    """Return a new immutable sequence; never rewrite an earlier decision."""
    return (*existing, dict(decision))
