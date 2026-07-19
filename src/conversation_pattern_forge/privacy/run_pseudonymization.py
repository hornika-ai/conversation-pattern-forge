"""Run-scoped reversible pseudonymization for the private-validation boundary.

The mapping produced by this module is intentionally suitable only for a
restricted external artifact store.  It must never be written into the
repository or copied into derived ranking artifacts.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field


PSEUDONYMIZER_VERSION = "private-run-hmac-sha256/1.0.0"
MINIMUM_SECRET_BYTES = 32


class PseudonymizationError(ValueError):
    """Fail-closed pseudonymization error without source identity details."""


@dataclass(slots=True)
class PrivateRunPseudonymizer:
    """Create deterministic HMAC pseudonyms within one explicitly keyed run."""

    secret: bytes
    _registered: dict[str, bytes] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        if not isinstance(self.secret, bytes) or len(self.secret) < MINIMUM_SECRET_BYTES:
            raise PseudonymizationError("run secret must contain at least 32 bytes")

    def _derive(self, prefix: str, domain: str, identity: str) -> str:
        if not identity:
            raise PseudonymizationError("source identity must be non-empty")
        source_key = f"{domain}\0{identity}".encode("utf-8")
        digest = hmac.new(self.secret, source_key, hashlib.sha256).hexdigest()
        pseudonym = f"{prefix}-{digest[:32]}"
        prior = self._registered.get(pseudonym)
        if prior is not None and not hmac.compare_digest(prior, source_key):
            raise PseudonymizationError("pseudonym collision detected")
        self._registered[pseudonym] = source_key
        return pseudonym

    def conversation(self, source_conversation_id: str) -> str:
        return self._derive("pconv", "conversation", source_conversation_id)

    def message(
        self,
        source_conversation_id: str,
        *,
        source_message_id: str | None,
        source_node_id: str,
    ) -> str:
        identity_kind = "message_id" if source_message_id is not None else "node_id"
        identity = source_message_id if source_message_id is not None else source_node_id
        return self._derive(
            "pmsg",
            "message",
            f"{source_conversation_id}\0{identity_kind}\0{identity}",
        )

    def candidate(self, source_conversation_id: str, candidate_hash: str) -> str:
        return self._derive(
            "pcandidate",
            "candidate",
            f"{source_conversation_id}\0{candidate_hash}",
        )

    def mapping_node_reference(
        self,
        source_conversation_id: str,
        opaque_corpus_reference: str,
    ) -> str:
        """Pseudonymize a non-message branch target in a separate HMAC domain."""
        return self._derive(
            "pnode",
            "mapping_node_reference",
            f"{source_conversation_id}\0{opaque_corpus_reference}",
        )

    def question_hash(self, question: str) -> str:
        digest = hmac.new(
            self.secret,
            f"question\0{question.strip()}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return f"hmac-sha256:{digest}"
