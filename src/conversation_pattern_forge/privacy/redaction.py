"""Redaction pipeline contract for future implementation."""

REDACTION_STAGES = (
    "minimization",
    "pseudonymization",
    "identifier_removal",
    "sensitive_path_and_url_removal",
    "excerpt_reduction",
    "automatic_check",
    "human_review",
    "explicit_approval",
)
