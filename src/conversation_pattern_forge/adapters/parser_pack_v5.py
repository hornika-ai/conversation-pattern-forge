"""Read-only adapter for the repository-owned Parser-shaped public contract.

This module does not claim exact Parser V5 compatibility. The real V5 contract
is not present in the public repository, and the private adapter remains closed.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from conversation_pattern_forge.corpus.models import CorpusConversation, CorpusMessage, CorpusPack
from conversation_pattern_forge.serialization import canonical_hash


ADAPTER_CONTRACT_VERSION = "parser-shaped-public/1.0.0"
ADAPTER_VERSION = "parser-shaped-public-adapter/1.0.0"
SOURCE_MUTATION_ALLOWED = False
PRIVATE_VALIDATION_READY = False
CONVERSATION_RECORDS_FILE = "conversation_records.jsonl"
MESSAGE_RECORDS_FILE = "message_records.jsonl"
MANIFEST_FILE = "manifest.json"
PUBLIC_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class ParserShapedPackError(ValueError):
    """Fail-closed validation error that never includes record payloads."""


def _fail(code: str, detail: str) -> ParserShapedPackError:
    return ParserShapedPackError(f"{code}: {detail}")


def _file_hash(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _require_plain_file(root: Path, name: str) -> Path:
    path = root / name
    if path.is_symlink():
        raise _fail("unsafe_path", f"{name} must not be a symlink")
    if not path.is_file():
        raise _fail("missing_file", f"required file {name} is absent")
    return path


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise _fail("invalid_json", f"{label} is not valid UTF-8 JSON") from error
    if not isinstance(value, dict):
        raise _fail("invalid_record", f"{label} must contain a JSON object")
    return value


def _read_jsonl(path: Path, label: str) -> list[dict[str, Any]]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as error:
        raise _fail("invalid_encoding", f"{label} must be UTF-8") from error
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            raise _fail("blank_record", f"{label} line {line_number} is blank")
        try:
            value = json.loads(line)
        except json.JSONDecodeError as error:
            raise _fail("invalid_json", f"{label} line {line_number} is invalid") from error
        if not isinstance(value, dict):
            raise _fail("invalid_record", f"{label} line {line_number} must be an object")
        records.append(value)
    return records


def _require_exact_keys(
    record: dict[str, Any], *, required: set[str], optional: set[str], label: str
) -> None:
    missing = required - set(record)
    unexpected = set(record) - required - optional
    if missing:
        raise _fail("missing_field", f"{label} lacks {','.join(sorted(missing))}")
    if unexpected:
        raise _fail("unknown_field", f"{label} contains {','.join(sorted(unexpected))}")


def _require_identifier(value: Any, *, label: str) -> str:
    if not isinstance(value, str) or PUBLIC_ID_PATTERN.fullmatch(value) is None:
        raise _fail("invalid_id", f"{label} must use the public identifier alphabet")
    return value


def _require_position(value: Any, *, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise _fail("invalid_order", f"{label} must be a non-negative integer")
    return value


def _validate_optional_datetime(record: dict[str, Any], *, label: str) -> None:
    value = record.get("created_at")
    if value is None:
        return
    if not isinstance(value, str):
        raise _fail("invalid_datetime", f"{label} created_at must be a string")
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise _fail("invalid_datetime", f"{label} created_at is invalid") from error


def _validate_manifest(manifest: dict[str, Any]) -> None:
    required = {
        "dataset_id",
        "source_class",
        "redaction_version",
        "approval_status",
        "approved_at",
        "content_hashes",
        "restrictions_of_use",
        "pack_schema",
        "contract_version",
        "pack_id",
        "conversation_records",
        "message_records",
        "conversation_count",
        "message_count",
    }
    missing = required - set(manifest)
    if missing:
        raise _fail("invalid_manifest", f"manifest lacks {','.join(sorted(missing))}")
    if manifest["source_class"] != "synthetic" or manifest["approval_status"] != "synthetic_fixture":
        raise _fail("unsafe_source", "public adapter accepts synthetic_fixture data only")
    if manifest["contract_version"] != ADAPTER_CONTRACT_VERSION:
        raise _fail("unsupported_contract", "manifest contract version is unsupported")
    if manifest["conversation_records"] != CONVERSATION_RECORDS_FILE:
        raise _fail("invalid_manifest", "unexpected conversation record filename")
    if manifest["message_records"] != MESSAGE_RECORDS_FILE:
        raise _fail("invalid_manifest", "unexpected message record filename")


def adapt_public_parser_shaped_pack(pack_directory: Path) -> CorpusPack:
    """Validate and load a synthetic public pack without mutating its files."""
    root = Path(pack_directory)
    if root.is_symlink():
        raise _fail("unsafe_path", "pack directory must not be a symlink")
    if not root.is_dir():
        raise _fail("missing_pack", "pack directory does not exist")

    manifest_path = _require_plain_file(root, MANIFEST_FILE)
    conversations_path = _require_plain_file(root, CONVERSATION_RECORDS_FILE)
    messages_path = _require_plain_file(root, MESSAGE_RECORDS_FILE)
    paths = (manifest_path, conversations_path, messages_path)
    before = {path.name: _file_hash(path) for path in paths}

    manifest = _read_json(manifest_path, MANIFEST_FILE)
    _validate_manifest(manifest)
    declared_hashes = manifest["content_hashes"]
    if not isinstance(declared_hashes, dict):
        raise _fail("invalid_manifest", "content_hashes must be an object")
    for path in (conversations_path, messages_path):
        if declared_hashes.get(path.name) != before[path.name]:
            raise _fail("hash_mismatch", f"declared hash for {path.name} does not match")

    conversation_records = _read_jsonl(conversations_path, CONVERSATION_RECORDS_FILE)
    message_records = _read_jsonl(messages_path, MESSAGE_RECORDS_FILE)

    conversations_by_id: dict[str, dict[str, Any]] = {}
    conversation_positions: set[int] = set()
    for line_number, record in enumerate(conversation_records, start=1):
        label = f"conversation record line {line_number}"
        _require_exact_keys(
            record,
            required={"conversation_id", "position"},
            optional={"created_at"},
            label=label,
        )
        conversation_id = _require_identifier(record["conversation_id"], label="conversation_id")
        position = _require_position(record["position"], label="conversation position")
        _validate_optional_datetime(record, label=label)
        if conversation_id in conversations_by_id:
            raise _fail("duplicate_id", "conversation_id must be unique")
        if position in conversation_positions:
            raise _fail("invalid_order", "conversation positions must be unique")
        conversations_by_id[conversation_id] = record
        conversation_positions.add(position)

    if sorted(conversation_positions) != list(range(len(conversation_records))):
        raise _fail("invalid_order", "conversation positions must be contiguous from zero")

    messages_by_conversation: dict[str, list[CorpusMessage]] = {
        conversation_id: [] for conversation_id in conversations_by_id
    }
    message_ids: set[str] = set()
    for line_number, record in enumerate(message_records, start=1):
        label = f"message record line {line_number}"
        _require_exact_keys(
            record,
            required={"message_id", "conversation_id", "role", "content", "position"},
            optional={"created_at"},
            label=label,
        )
        message_id = _require_identifier(record["message_id"], label="message_id")
        conversation_id = _require_identifier(record["conversation_id"], label="conversation_id")
        if message_id in message_ids:
            raise _fail("duplicate_id", "message_id must be unique across the pack")
        if conversation_id not in conversations_by_id:
            raise _fail("orphan_message", "message references an unknown conversation")
        role = record["role"]
        if role not in {"user", "assistant"}:
            raise _fail("unknown_role", "message role must be user or assistant")
        if not isinstance(record["content"], str) or not record["content"].strip():
            raise _fail("invalid_content", "message content must be a non-empty string")
        _validate_optional_datetime(record, label=label)
        message = CorpusMessage(
            message_id=message_id,
            conversation_id=conversation_id,
            role=role,
            content=record["content"],
            position=_require_position(record["position"], label="message position"),
            created_at=record.get("created_at"),
        )
        message_ids.add(message_id)
        messages_by_conversation[conversation_id].append(message)

    conversations: list[CorpusConversation] = []
    for conversation_id, record in sorted(
        conversations_by_id.items(), key=lambda item: item[1]["position"]
    ):
        ordered_messages = tuple(
            sorted(messages_by_conversation[conversation_id], key=lambda item: item.position)
        )
        if not ordered_messages:
            raise _fail("missing_message", "every conversation requires at least one message")
        if [item.position for item in ordered_messages] != list(range(len(ordered_messages))):
            raise _fail(
                "invalid_order",
                "message positions must be unique, contiguous, and start at zero",
            )
        conversations.append(
            CorpusConversation(
                conversation_id=conversation_id,
                position=record["position"],
                source_class=manifest["source_class"],
                messages=ordered_messages,
                created_at=record.get("created_at"),
            )
        )

    if len(conversations) != manifest["conversation_count"]:
        raise _fail("count_mismatch", "conversation count differs from manifest")
    if len(message_records) != manifest["message_count"]:
        raise _fail("count_mismatch", "message count differs from manifest")

    after = {path.name: _file_hash(path) for path in paths}
    if before != after:
        raise _fail("source_changed", "pack changed while it was being read")
    source_hash = canonical_hash(
        {
            "manifest": {
                key: value for key, value in manifest.items() if key != "content_hashes"
            },
            "conversation_records": conversation_records,
            "message_records": message_records,
            "file_hashes": {
                name: digest for name, digest in sorted(before.items()) if name != MANIFEST_FILE
            },
        }
    )
    return CorpusPack(
        pack_id=manifest["pack_id"],
        pack_schema=manifest["pack_schema"],
        contract_version=manifest["contract_version"],
        source_class=manifest["source_class"],
        conversations=tuple(conversations),
        source_hash=source_hash,
    )


def adapt_private_pack(*_args: object, **_kwargs: object) -> None:
    raise NotImplementedError(
        "Private Validation Lane is not ready; the private pack must not be opened."
    )
