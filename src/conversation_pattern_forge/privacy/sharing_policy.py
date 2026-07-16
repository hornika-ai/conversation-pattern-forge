"""Public/private lane guards that are functional at scaffold time."""

import os


PUBLIC_SOURCE_CLASSES = frozenset({"synthetic", "explicitly_approved"})


def safe_demo_mode_enabled() -> bool:
    return os.environ.get("SAFE_DEMO_MODE", "1") != "0"


def public_source_allowed(source_class: str, approval_status: str) -> bool:
    if source_class == "synthetic":
        return approval_status.startswith("synthetic")
    return source_class == "explicitly_approved" and approval_status == "approved_for_repository"
