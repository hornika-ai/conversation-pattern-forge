"""Read-only consumer for the pinned ``openai-obsidian-pack-v1.4`` contract.

The reader validates the public contract snapshot and the record envelopes before
exposing source identities to the dedicated normalizer.  It never opens payloads
under ``20_Files`` and never writes into the input pack.
"""

from __future__ import annotations

import hashlib
import json
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from conversation_pattern_forge.adapters.schema_guard import (
    ProjectSchemaValidationError,
    validate_project_schema,
)
from conversation_pattern_forge.serialization import canonical_hash


PACK_SCHEMA = "openai-obsidian-pack-v1.4"
CONTRACT_BUNDLE_VERSION = "1.0.2"
CONTRACT_MANIFEST_SHA256 = (
    "94e535b7a6255e531a2cde34bb42eb7c544efa6d0a4e404bbd815525016192bc"
)
UPSTREAM_COMMIT = "21605d162220d4658b23de30077d52cd79237ffb"
ADAPTER_VERSION = "parser-pack-v14-reader/1.3.0"
CONVERSATION_NOTE_LOCATOR_PATH = "40_Views/conversation_note_locators.jsonl"


class ParserPackV14Error(ValueError):
    """Fail-closed error without source payloads or absolute paths."""


def _fail(code: str, detail: str) -> ParserPackV14Error:
    return ParserPackV14Error(f"parser_pack_v14:{code}:{detail}")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def contract_snapshot_root() -> Path:
    return (
        Path(__file__).resolve().parents[3]
        / "contracts/upstream/parser/openai-obsidian-pack-v1.4"
    )


def _read_json_object(path: Path, *, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise _fail("invalid_json", f"{label} is not valid UTF-8 JSON") from error
    if not isinstance(value, dict):
        raise _fail("invalid_record", f"{label} must be an object")
    return value


def verify_contract_snapshot(snapshot: Path | None = None) -> dict[str, Any]:
    """Verify the immutable bundle using only its self-contained manifest."""
    root = snapshot or contract_snapshot_root()
    if root.is_symlink() or not root.is_dir():
        raise _fail("invalid_contract", "contract snapshot must be a plain directory")
    manifest_path = root / "contract-manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise _fail("invalid_contract", "contract-manifest.json is missing")
    if _sha256_file(manifest_path) != CONTRACT_MANIFEST_SHA256:
        raise _fail("contract_hash_mismatch", "contract manifest hash differs from pin")
    manifest = _read_json_object(manifest_path, label="contract manifest")
    if manifest.get("contract_version") != CONTRACT_BUNDLE_VERSION:
        raise _fail("unsupported_contract", "contract bundle version differs from pin")
    if manifest.get("pack_schema") != PACK_SCHEMA:
        raise _fail("unsupported_schema", "contract pack schema differs from pin")
    declared = manifest.get("file_hashes")
    if not isinstance(declared, dict) or not declared:
        raise _fail("invalid_contract", "contract file hashes are missing")
    entries = tuple(root.rglob("*"))
    if any(path.is_symlink() for path in entries):
        raise _fail("invalid_contract", "contract snapshot contains a symlink")
    actual_files = {
        path.relative_to(root).as_posix()
        for path in entries
        if path.is_file()
    }
    expected_files = set(declared) | {"contract-manifest.json"}
    if actual_files != expected_files:
        raise _fail("contract_file_set_mismatch", "contract snapshot file set differs")
    for relative, expected_hash in sorted(declared.items()):
        path = root / relative
        if path.is_symlink() or not path.is_file():
            raise _fail("invalid_contract", "contract snapshot contains an unsafe entry")
        if _sha256_file(path) != expected_hash:
            raise _fail("contract_hash_mismatch", f"bundle hash mismatch for {relative}")
    return manifest


@dataclass(frozen=True, slots=True)
class ParserPackManifestV14:
    schema_version: str
    emitted_conversations: int
    parsed_conversations: int
    raw: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ParserNavigationArtifactV14:
    state: str
    relative_path: str | None
    record_count: int


@dataclass(frozen=True, slots=True)
class ParserConversationNoteLocatorRecordV14:
    conversation_id: str
    relative_note_path: str
    raw: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ParserConversationRecordV14:
    conversation_id: str
    created_at: str | None
    updated_at: str | None
    message_count: int
    file_reference_count: int
    has_warnings: bool
    raw: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ParserMessageRecordV14:
    conversation_id: str
    node_id: str
    message_id: str | None
    parent_id: str | None
    child_ids: tuple[str, ...]
    author_role: str | None
    content_type: str | None
    text: str
    non_text_parts: tuple[Any, ...]
    raw_metadata: dict[str, Any]
    create_time: str | None
    update_time: str | None
    raw: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ParserAssetLinkRecordV14:
    asset_ref_id: str
    conversation_id: str
    message_id: str | None
    asset_status: str
    file_role: str
    provenance_status: str
    origin_classification: str
    origin_confidence: str
    raw_reference: Any
    proof_path: str
    source_origin_fields: dict[str, Any]
    raw: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ParserPackV14Raw:
    manifest: ParserPackManifestV14
    conversations: tuple[ParserConversationRecordV14, ...]
    messages: tuple[ParserMessageRecordV14, ...]
    asset_links: tuple[ParserAssetLinkRecordV14, ...]
    conversation_note_locator: ParserNavigationArtifactV14
    conversation_note_locators: tuple[ParserConversationNoteLocatorRecordV14, ...]
    source_hash: str
    file_hashes: dict[str, str]


def _plain_required_file(root: Path, relative: str) -> Path:
    path = root / relative
    if path.is_symlink() or not path.is_file():
        raise _fail("missing_required_file", f"required evidence file is unsafe or absent: {relative}")
    return path


def _file_state(path: Path) -> tuple[str, int, int, int]:
    value = path.stat()
    return (_sha256_file(path), value.st_ino, value.st_size, value.st_mtime_ns)


def _metadata_state(path: Path) -> tuple[int, int, int]:
    value = path.stat()
    return (value.st_ino, value.st_size, value.st_mtime_ns)


def validate_conversation_note_relative_path(value: str) -> str:
    """Validate a Parser-owned POSIX path without applying Markdown rules."""
    if (
        not isinstance(value, str)
        or not value
        or "\\" in value
        or any(ord(character) < 32 or ord(character) == 127 for character in value)
    ):
        raise _fail(
            "invalid_locator_path",
            "conversation note path is not controlled POSIX text",
        )
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise _fail(
            "invalid_locator_path",
            "conversation note path contains an unsafe segment",
        )
    path = PurePosixPath(value)
    if path.is_absolute() or not path.parts or path.parts[0] != "10_Conversations":
        raise _fail(
            "invalid_locator_path",
            "conversation note path must stay below 10_Conversations",
        )
    if path.suffix.lower() != ".md":
        raise _fail("invalid_locator_path", "conversation note path must target Markdown")
    return path.as_posix()


def _plain_note_target(root: Path, relative: str) -> Path:
    current = root
    for part in PurePosixPath(relative).parts:
        current = current / part
        if current.is_symlink():
            raise _fail("unsafe_locator_target", "conversation note path crosses a symlink")
    try:
        mode = current.stat().st_mode
    except OSError as error:
        raise _fail("missing_locator_target", "conversation note target is unavailable") from error
    if not stat.S_ISREG(mode):
        raise _fail("unsafe_locator_target", "conversation note target must be a plain file")
    return current


def _validate_record(record: dict[str, Any], schema: dict[str, Any], *, label: str) -> None:
    try:
        validate_project_schema(record, schema)
    except ProjectSchemaValidationError as error:
        raise _fail("schema_validation", f"{label} violates its closed envelope") from error


def _read_jsonl(path: Path, schema: dict[str, Any], *, label: str) -> list[dict[str, Any]]:
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise _fail("invalid_jsonl", f"{label} is not readable UTF-8") from error
    if raw == "":
        return []
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(raw.splitlines(), start=1):
        if not line.strip():
            raise _fail("invalid_jsonl", f"{label} contains a blank record at line {line_number}")
        try:
            value = json.loads(line)
        except json.JSONDecodeError as error:
            raise _fail("invalid_jsonl", f"{label} has invalid JSON at line {line_number}") from error
        if not isinstance(value, dict):
            raise _fail("invalid_record", f"{label} line {line_number} must be an object")
        _validate_record(value, schema, label=f"{label} line {line_number}")
        records.append(value)
    return records


def _schema(root: Path, name: str) -> dict[str, Any]:
    return _read_json_object(root / name, label=name)


def _as_manifest(value: dict[str, Any]) -> ParserPackManifestV14:
    return ParserPackManifestV14(
        schema_version=value["schema_version"],
        emitted_conversations=value["counts"]["emitted_conversations"],
        parsed_conversations=value["counts"]["parsed_conversations"],
        raw=value,
    )


def _as_conversation(value: dict[str, Any]) -> ParserConversationRecordV14:
    return ParserConversationRecordV14(
        conversation_id=value["conversation_id"],
        created_at=value["created_at"],
        updated_at=value["updated_at"],
        message_count=value["message_count"],
        file_reference_count=value["file_reference_count"],
        has_warnings=value["has_warnings"],
        raw=value,
    )


def _as_message(value: dict[str, Any]) -> ParserMessageRecordV14:
    return ParserMessageRecordV14(
        conversation_id=value["conversation_id"],
        node_id=value["node_id"],
        message_id=value["message_id"],
        parent_id=value["parent_id"],
        child_ids=tuple(value["child_ids"]),
        author_role=value["author_role"],
        content_type=value["content_type"],
        text=value["text"],
        non_text_parts=tuple(value["non_text_parts"]),
        raw_metadata=value["raw_metadata"],
        create_time=value["create_time"],
        update_time=value["update_time"],
        raw=value,
    )


def _as_asset(value: dict[str, Any]) -> ParserAssetLinkRecordV14:
    return ParserAssetLinkRecordV14(
        asset_ref_id=value["asset_ref_id"],
        conversation_id=value["conversation_id"],
        message_id=value["message_id"],
        asset_status=value["asset_status"],
        file_role=value["file_role"],
        provenance_status=value["provenance_status"],
        origin_classification=value["origin_classification"],
        origin_confidence=value["origin_confidence"],
        raw_reference=value["raw_reference"],
        proof_path=value["proof_path"],
        source_origin_fields=value["source_origin_fields"],
        raw=value,
    )


def _as_locator(value: dict[str, Any]) -> ParserConversationNoteLocatorRecordV14:
    return ParserConversationNoteLocatorRecordV14(
        conversation_id=value["conversation_id"],
        relative_note_path=value["relative_note_path"],
        raw=value,
    )


def read_parser_pack_v14(pack_directory: Path) -> ParserPackV14Raw:
    """Read a V1.4 pack fail-closed, using only its required evidence files."""
    verify_contract_snapshot()
    contract_root = contract_snapshot_root()
    layout = _read_json_object(contract_root / "pack-layout.json", label="pack layout")
    required = tuple(layout["required_files"])

    root = Path(pack_directory)
    if root.is_symlink() or not root.is_dir():
        raise _fail("unsafe_path", "pack root must be an existing plain directory")
    allowed_top_level = {
        "00_Home.md",
        "10_Conversations",
        "20_Files",
        "30_Contexts",
        "40_Views",
        "90_Evidence",
        "_logs",
        "logs",
    }
    top_level = tuple(root.iterdir())
    if any(path.is_symlink() for path in top_level):
        raise _fail("unsafe_path", "pack root contains a symlink")
    if any(path.name not in allowed_top_level for path in top_level):
        raise _fail("pack_layout_mismatch", "pack root contains an undeclared entry")
    home = root / "00_Home.md"
    if home.exists() and not home.is_file():
        raise _fail("pack_layout_mismatch", "00_Home.md must be a plain file")
    evidence = root / "90_Evidence"
    if evidence.is_symlink() or not evidence.is_dir():
        raise _fail("missing_evidence", "pack root must contain a plain 90_Evidence directory")

    required_paths = {
        relative: _plain_required_file(root, relative) for relative in required
    }
    expected_evidence_names = {Path(relative).name for relative in required}
    actual_evidence_names = {path.name for path in evidence.iterdir()}
    if actual_evidence_names != expected_evidence_names:
        raise _fail("evidence_file_set_mismatch", "90_Evidence file set differs from contract")
    if any(path.is_symlink() or not path.is_file() for path in evidence.iterdir()):
        raise _fail("unsafe_path", "90_Evidence contains a non-plain entry")

    before = {relative: _file_state(path) for relative, path in required_paths.items()}
    manifest_value = _read_json_object(evidence / "pack_manifest.json", label="pack manifest")
    manifest_schema = _schema(contract_root, "pack-manifest.schema.json")
    _validate_record(manifest_value, manifest_schema, label="pack manifest")
    if manifest_value.get("schema_version") != PACK_SCHEMA:
        raise _fail("unsupported_schema", "pack schema version is not openai-obsidian-pack-v1.4")

    conversation_values = _read_jsonl(
        evidence / "conversations.jsonl",
        _schema(contract_root, "conversation-record.schema.json"),
        label="conversations.jsonl",
    )
    message_values = _read_jsonl(
        evidence / "messages.jsonl",
        _schema(contract_root, "message-record.schema.json"),
        label="messages.jsonl",
    )
    asset_values = _read_jsonl(
        evidence / "asset_links.jsonl",
        _schema(contract_root, "asset-link-record.schema.json"),
        label="asset_links.jsonl",
    )

    conversations = tuple(_as_conversation(value) for value in conversation_values)
    messages = tuple(_as_message(value) for value in message_values)
    assets = tuple(_as_asset(value) for value in asset_values)
    conversation_ids = [item.conversation_id for item in conversations]
    if any(not item for item in conversation_ids):
        raise _fail("invalid_id", "conversation_id must be non-empty")
    if len(conversation_ids) != len(set(conversation_ids)):
        raise _fail("duplicate_id", "conversation_id must be unique")
    known_conversations = set(conversation_ids)

    navigation_value = manifest_value["navigation"]["conversation_note_locator"]
    navigation = ParserNavigationArtifactV14(
        state=navigation_value["state"],
        relative_path=navigation_value["relative_path"],
        record_count=navigation_value["record_count"],
    )
    canonical_locator = root / CONVERSATION_NOTE_LOCATOR_PATH
    locator_records: tuple[ParserConversationNoteLocatorRecordV14, ...]
    locator_target_states: dict[str, tuple[int, int, int]] = {}
    if navigation.state == "emitted":
        if navigation.relative_path != CONVERSATION_NOTE_LOCATOR_PATH:
            raise _fail(
                "invalid_locator_descriptor",
                "emitted locator path differs from contract",
            )
        locator_path = _plain_required_file(root, CONVERSATION_NOTE_LOCATOR_PATH)
        before[CONVERSATION_NOTE_LOCATOR_PATH] = _file_state(locator_path)
        locator_values = _read_jsonl(
            locator_path,
            _schema(contract_root, "conversation-note-locator.schema.json"),
            label="conversation_note_locators.jsonl",
        )
        locator_records = tuple(_as_locator(value) for value in locator_values)
        locator_ids = [item.conversation_id for item in locator_records]
        if len(locator_ids) != len(set(locator_ids)):
            raise _fail(
                "duplicate_locator",
                "locator conversation identities must be unique",
            )
        locator_paths = [
            validate_conversation_note_relative_path(item.relative_note_path)
            for item in locator_records
        ]
        if len(locator_paths) != len(set(locator_paths)):
            raise _fail("duplicate_locator", "locator note paths must be unique")
        if navigation.record_count != len(locator_records):
            raise _fail(
                "locator_count_mismatch",
                "locator descriptor count differs from records",
            )
        if set(locator_ids) != known_conversations:
            raise _fail(
                "locator_conversation_mismatch",
                "locator records must exactly cover conversations",
            )
        for relative_path in locator_paths:
            target = _plain_note_target(root, relative_path)
            locator_target_states[relative_path] = _metadata_state(target)
    elif navigation.state == "not_emitted":
        if navigation.relative_path is not None or navigation.record_count != 0:
            raise _fail(
                "invalid_locator_descriptor",
                "not-emitted locator descriptor is inconsistent",
            )
        if canonical_locator.exists() or canonical_locator.is_symlink():
            raise _fail("unexpected_locator_file", "not-emitted locator file must be absent")
        locator_records = ()
    else:  # The closed schema should reject this first; retain a local fail-closed guard.
        raise _fail("invalid_locator_descriptor", "locator state is unsupported")
    message_keys = [
        (item.conversation_id, item.message_id)
        for item in messages
        if item.message_id is not None
    ]
    if any(not message_id for _, message_id in message_keys):
        raise _fail("invalid_id", "non-null message_id must be non-empty")
    if len(message_keys) != len(set(message_keys)):
        raise _fail("duplicate_id", "non-null message_id must be unique within a conversation")
    node_keys = [(item.conversation_id, item.node_id) for item in messages]
    if any(not item.node_id for item in messages):
        raise _fail("invalid_id", "node_id must be non-empty")
    if len(node_keys) != len(set(node_keys)):
        raise _fail("duplicate_id", "node_id must be unique within a conversation")
    asset_ids = [item.asset_ref_id for item in assets]
    if any(not item for item in asset_ids):
        raise _fail("invalid_id", "asset_ref_id must be non-empty")
    if len(asset_ids) != len(set(asset_ids)):
        raise _fail("duplicate_id", "asset_ref_id must be unique")
    if any(item.conversation_id not in known_conversations for item in messages):
        raise _fail("orphan_message", "message references an unknown conversation")
    if any(item.conversation_id not in known_conversations for item in assets):
        raise _fail("orphan_asset", "asset references an unknown conversation")
    known_message_keys = set(message_keys)
    if any(
        item.message_id is not None
        and (item.conversation_id, item.message_id) not in known_message_keys
        for item in assets
    ):
        raise _fail("orphan_asset", "asset references an unknown conversation-scoped message identity")

    manifest = _as_manifest(manifest_value)
    if manifest.emitted_conversations != len(conversations):
        raise _fail("count_mismatch", "emitted conversation count differs from records")
    message_counts: dict[str, int] = {item: 0 for item in known_conversations}
    asset_counts: dict[str, int] = {item: 0 for item in known_conversations}
    for message in messages:
        message_counts[message.conversation_id] += 1
    for asset in assets:
        asset_counts[asset.conversation_id] += 1
    for conversation in conversations:
        if conversation.message_count != message_counts[conversation.conversation_id]:
            raise _fail("count_mismatch", "conversation message_count includes all branch rows")
        if conversation.file_reference_count != asset_counts[conversation.conversation_id]:
            raise _fail("count_mismatch", "conversation file_reference_count differs from assets")

    after = {relative: _file_state(path) for relative, path in required_paths.items()}
    if navigation.state == "emitted":
        after[CONVERSATION_NOTE_LOCATOR_PATH] = _file_state(
            root / CONVERSATION_NOTE_LOCATOR_PATH
        )
    if before != after:
        raise _fail("source_changed", "pack changed while it was being read")
    if locator_target_states != {
        relative: _metadata_state(root.joinpath(*PurePosixPath(relative).parts))
        for relative in locator_target_states
    }:
        raise _fail(
            "source_changed",
            "conversation note targets changed while the pack was read",
        )

    evidence_manifest = dict(manifest.raw)
    evidence_manifest.pop("navigation", None)
    semantic_payload = {
        "schema_version": manifest.schema_version,
        "manifest": evidence_manifest,
        "conversations": sorted(conversation_values, key=lambda item: item["conversation_id"]),
        "messages": sorted(
            message_values, key=lambda item: (item["conversation_id"], item["node_id"])
        ),
        "asset_links": sorted(asset_values, key=lambda item: item["asset_ref_id"]),
        "contract_manifest_sha256": CONTRACT_MANIFEST_SHA256,
    }
    return ParserPackV14Raw(
        manifest=manifest,
        conversations=conversations,
        messages=messages,
        asset_links=assets,
        conversation_note_locator=navigation,
        conversation_note_locators=locator_records,
        source_hash=canonical_hash(semantic_payload),
        file_hashes={
            relative: f"sha256:{before[relative][0]}"
            for relative in sorted(required_paths)
        },
    )
