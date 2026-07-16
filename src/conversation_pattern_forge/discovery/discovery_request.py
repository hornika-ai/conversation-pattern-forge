"""Versioned human discovery request contract."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any

from conversation_pattern_forge.contracts import ProviderMode
from conversation_pattern_forge.serialization import canonical_json


SCHEMA = "schemas/discovery_request.schema.json"
COMPONENT_STATUS = "implemented_first_milestone"
REQUEST_KINDS = frozenset({"discover", "drill_down"})


@dataclass(frozen=True, slots=True)
class DiscoveryRequest:
    request_id: str
    version: int
    request_kind: str
    human_request: str
    created_at: str
    scan_spec_id: str | None = None
    compiled_by: str = ProviderMode.SYNTHETIC_FIXTURE.value

    def __post_init__(self) -> None:
        if not self.request_id or self.version < 1 or not self.human_request.strip():
            raise ValueError("DiscoveryRequest requires a non-empty id/request and version >= 1")
        if self.request_kind not in REQUEST_KINDS:
            raise ValueError(f"unsupported request_kind: {self.request_kind}")
        ProviderMode(self.compiled_by)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return canonical_json(self)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "DiscoveryRequest":
        return cls(**value)

    @classmethod
    def from_json(cls, value: str) -> "DiscoveryRequest":
        return cls.from_dict(json.loads(value))
