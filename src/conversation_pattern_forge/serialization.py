"""Canonical JSON helpers used by deterministic public-lane contracts."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, is_dataclass
from enum import Enum
from typing import Any


def to_primitive(value: Any) -> Any:
    """Convert supported contract values into JSON-compatible primitives."""
    if is_dataclass(value):
        return to_primitive(asdict(value))
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Mapping):
        return {str(key): to_primitive(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [to_primitive(item) for item in value]
    return value


def canonical_json(value: Any) -> str:
    """Serialize with the one byte-stable representation used for public hashes."""
    return json.dumps(
        to_primitive(value),
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )


def pretty_json(value: Any) -> str:
    """Serialize a human-inspectable representation with stable key ordering."""
    return json.dumps(to_primitive(value), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def canonical_hash(value: Any) -> str:
    """Return a namespaced SHA-256 over :func:`canonical_json`."""
    digest = hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()
    return f"sha256:{digest}"
