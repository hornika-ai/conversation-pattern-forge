"""Immutable, versioned specification for a deterministic corpus scan."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from conversation_pattern_forge.serialization import canonical_hash, canonical_json


SCHEMA = "schemas/scan_spec.schema.json"
COMPONENT_STATUS = "implemented_first_milestone"
SEMVER = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")


@dataclass(frozen=True, slots=True)
class ScanSpec:
    scan_spec_id: str
    version: str
    dimensions: tuple[str, ...]
    weights_version: str
    taxonomy_version: str
    query_constraints: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.scan_spec_id or not SEMVER.fullmatch(self.version):
            raise ValueError("ScanSpec requires an id and semantic version")
        if not self.dimensions or len(self.dimensions) != len(set(self.dimensions)):
            raise ValueError("ScanSpec dimensions must be non-empty and unique")

    @property
    def spec_hash(self) -> str:
        return canonical_hash(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            "scan_spec_id": self.scan_spec_id,
            "version": self.version,
            "dimensions": list(self.dimensions),
            "weights_version": self.weights_version,
            "taxonomy_version": self.taxonomy_version,
            "query_constraints": self.query_constraints,
        }

    def to_json(self) -> str:
        return canonical_json(self.to_dict())

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "ScanSpec":
        return cls(**{**value, "dimensions": tuple(value["dimensions"])})

    @classmethod
    def from_json(cls, value: str) -> "ScanSpec":
        return cls.from_dict(json.loads(value))
