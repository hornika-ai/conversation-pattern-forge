"""Shared scaffold-level contract vocabulary."""

from enum import StrEnum


class PrimaryRoute(StrEnum):
    WORKFLOW = "workflow"
    NON_WORKFLOW = "non_workflow"
    UNKNOWN = "unknown"


class ReviewAction(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"
    NEEDS_REVISION = "needs_revision"
    RECLASSIFY = "reclassify"


class ProviderMode(StrEnum):
    OPENAI_LIVE = "openai_live"
    CAPTURED_OPENAI_REPLAY = "captured_openai_replay"
    SYNTHETIC_FIXTURE = "synthetic_fixture"
