"""Provider modes and approval gate shared by future providers."""

from dataclasses import dataclass

from conversation_pattern_forge.contracts import ProviderMode


class ProviderPayloadRejected(ValueError):
    """Raised before any provider call when payload approval is insufficient."""


@dataclass(frozen=True)
class ProviderPayloadApproval:
    redacted: bool
    minimal: bool
    approved_for_model_processing: bool
    contains_private_identifiers: bool = False
    contains_absolute_paths: bool = False


def assert_provider_payload_allowed(approval: ProviderPayloadApproval) -> None:
    if not approval.redacted or not approval.minimal or not approval.approved_for_model_processing:
        raise ProviderPayloadRejected("Provider payload requires explicit, minimal, redacted approval.")
    if approval.contains_private_identifiers or approval.contains_absolute_paths:
        raise ProviderPayloadRejected("Provider payload contains private identifiers or paths.")


__all__ = ["ProviderMode", "ProviderPayloadApproval", "ProviderPayloadRejected", "assert_provider_payload_allowed"]
