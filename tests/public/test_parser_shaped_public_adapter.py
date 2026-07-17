import hashlib
import json
import shutil
from pathlib import Path

import pytest

from conversation_pattern_forge.adapters.parser_pack_v5 import (
    CONVERSATION_RECORDS_FILE,
    MESSAGE_RECORDS_FILE,
    ParserShapedPackError,
    adapt_public_parser_shaped_pack,
)
from conversation_pattern_forge.adapters.schema_guard import validate_project_schema
from conversation_pattern_forge.corpus.models import CorpusConversation, CorpusMessage


FIXTURE_RELATIVE = Path("fixtures/synthetic/parser_shaped_public_pack")


def _copy_pack(root_dir: Path, tmp_path: Path) -> Path:
    destination = tmp_path / "pack"
    shutil.copytree(root_dir / FIXTURE_RELATIVE, destination)
    return destination


def _hash(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _rewrite_records(pack: Path, name: str, records: list[dict[str, object]]) -> None:
    path = pack / name
    path.write_text("".join(json.dumps(item, separators=(",", ":")) + "\n" for item in records), encoding="utf-8")
    manifest_path = pack / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["content_hashes"][name] = _hash(path)
    if name == CONVERSATION_RECORDS_FILE:
        manifest["conversation_count"] = len(records)
    else:
        manifest["message_count"] = len(records)
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _records(pack: Path, name: str) -> list[dict[str, object]]:
    return [json.loads(line) for line in (pack / name).read_text(encoding="utf-8").splitlines()]


def test_record_level_files_validate_line_by_line_against_public_schemas(root_dir: Path):
    pack = root_dir / FIXTURE_RELATIVE
    pairs = (
        (CONVERSATION_RECORDS_FILE, "parser_shaped_conversation_record.schema.json"),
        (MESSAGE_RECORDS_FILE, "parser_shaped_message_record.schema.json"),
    )
    for records_name, schema_name in pairs:
        schema = json.loads((root_dir / "schemas" / schema_name).read_text(encoding="utf-8"))
        for line_number, line in enumerate((pack / records_name).read_text(encoding="utf-8").splitlines(), start=1):
            assert line_number >= 1
            validate_project_schema(json.loads(line), schema)


def test_adapter_is_read_only_and_returns_generic_source_explicit_pack(root_dir: Path):
    pack_path = root_dir / FIXTURE_RELATIVE
    before = {item.name: _hash(item) for item in pack_path.iterdir() if item.is_file()}

    pack = adapt_public_parser_shaped_pack(pack_path)

    after = {item.name: _hash(item) for item in pack_path.iterdir() if item.is_file()}
    assert before == after
    assert pack.pack_id == "parser-shaped-public-pack-v1"
    assert len(pack.conversations) == 4
    assert pack.message_count == 8
    assert pack.source_class == "synthetic"


def test_generic_conversation_model_does_not_force_synthetic_provenance():
    message = CorpusMessage(
        message_id="approved-message",
        conversation_id="approved-conversation",
        role="user",
        content="Create an approved public example.",
        position=0,
    )
    conversation = CorpusConversation(
        conversation_id="approved-conversation",
        position=0,
        source_class="explicitly_approved",
        messages=(message,),
    )
    assert conversation.source_class == "explicitly_approved"


def test_missing_record_file_fails_closed(root_dir: Path, tmp_path: Path):
    pack = _copy_pack(root_dir, tmp_path)
    (pack / MESSAGE_RECORDS_FILE).unlink()
    with pytest.raises(ParserShapedPackError, match="missing_file"):
        adapt_public_parser_shaped_pack(pack)


def test_invalid_json_fails_with_line_number_and_without_payload(root_dir: Path, tmp_path: Path):
    pack = _copy_pack(root_dir, tmp_path)
    path = pack / MESSAGE_RECORDS_FILE
    path.write_text("{invalid\n", encoding="utf-8")
    manifest_path = pack / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["content_hashes"][MESSAGE_RECORDS_FILE] = _hash(path)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ParserShapedPackError, match=r"invalid_json: message_records.jsonl line 1"):
        adapt_public_parser_shaped_pack(pack)


@pytest.mark.parametrize(
    ("record_file", "mutate", "error_code"),
    [
        (
            CONVERSATION_RECORDS_FILE,
            lambda records: records + [dict(records[0], position=len(records))],
            "duplicate_id",
        ),
        (
            MESSAGE_RECORDS_FILE,
            lambda records: records + [dict(records[0], position=2)],
            "duplicate_id",
        ),
        (
            MESSAGE_RECORDS_FILE,
            lambda records: [dict(records[0], conversation_id="missing-conversation"), *records[1:]],
            "orphan_message",
        ),
        (
            MESSAGE_RECORDS_FILE,
            lambda records: [dict(records[0], role="system"), *records[1:]],
            "unknown_role",
        ),
        (
            MESSAGE_RECORDS_FILE,
            lambda records: [dict(records[0], position=3), *records[1:]],
            "invalid_order",
        ),
    ],
)
def test_duplicate_or_orphan_or_invalid_role_and_order_fail_closed(
    root_dir: Path,
    tmp_path: Path,
    record_file: str,
    mutate,
    error_code: str,
):
    pack = _copy_pack(root_dir, tmp_path)
    _rewrite_records(pack, record_file, mutate(_records(pack, record_file)))
    with pytest.raises((ParserShapedPackError, ValueError), match=error_code):
        adapt_public_parser_shaped_pack(pack)


def test_manifest_hash_mismatch_fails_before_records_are_accepted(root_dir: Path, tmp_path: Path):
    pack = _copy_pack(root_dir, tmp_path)
    with (pack / MESSAGE_RECORDS_FILE).open("a", encoding="utf-8") as handle:
        handle.write("{}\n")
    with pytest.raises(ParserShapedPackError, match="hash_mismatch"):
        adapt_public_parser_shaped_pack(pack)
