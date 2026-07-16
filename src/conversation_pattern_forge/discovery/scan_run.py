"""Serializable provenance record for one deterministic scan execution."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from conversation_pattern_forge.serialization import canonical_json


SCHEMA = "schemas/scan_run.schema.json"
REPRODUCIBLE_HASHES_REQUIRED = True
COMPONENT_STATUS = "implemented_first_milestone"


@dataclass(frozen=True, slots=True)
class ScanRun:
    scan_run_id: str
    scan_spec_id: str
    pack_id: str
    adapter_version: str
    index_version: str
    counts: dict[str, int]
    input_hash: str
    result_hash: str
    source_class: str
    safe_demo_mode: bool
    versions: dict[str, str]
    hashes: dict[str, str]
    weights: dict[str, float]
    thresholds: dict[str, float | int]
    tie_breakers: tuple[str, ...]
    candidate_ids: tuple[str, ...]
    cluster_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.safe_demo_mode or self.source_class != "synthetic":
            raise ValueError("The first milestone ScanRun is synthetic safe-demo only")
        if set(self.counts) < {"conversations", "messages"}:
            raise ValueError("ScanRun counts require conversations and messages")
        if not self.input_hash.startswith("sha256:") or not self.result_hash.startswith("sha256:"):
            raise ValueError("ScanRun hashes must be namespaced SHA-256 values")

    def to_dict(self) -> dict[str, Any]:
        return {
            "scan_run_id": self.scan_run_id,
            "scan_spec_id": self.scan_spec_id,
            "pack_id": self.pack_id,
            "adapter_version": self.adapter_version,
            "index_version": self.index_version,
            "counts": self.counts,
            "input_hash": self.input_hash,
            "result_hash": self.result_hash,
            "source_class": self.source_class,
            "safe_demo_mode": self.safe_demo_mode,
            "versions": self.versions,
            "hashes": self.hashes,
            "weights": self.weights,
            "thresholds": self.thresholds,
            "tie_breakers": list(self.tie_breakers),
            "candidate_ids": list(self.candidate_ids),
            "cluster_ids": list(self.cluster_ids),
        }

    def to_json(self) -> str:
        return canonical_json(self.to_dict())

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "ScanRun":
        return cls(
            **{
                **value,
                "tie_breakers": tuple(value["tie_breakers"]),
                "candidate_ids": tuple(value["candidate_ids"]),
                "cluster_ids": tuple(value["cluster_ids"]),
            }
        )

    @classmethod
    def from_json(cls, value: str) -> "ScanRun":
        return cls.from_dict(json.loads(value))
