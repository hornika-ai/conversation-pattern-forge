import json
import shutil
from pathlib import Path

import pytest
import conversation_pattern_forge.adapters.parser_pack_v14 as reader_module

from conversation_pattern_forge.adapters.parser_pack_v14 import (
    PACK_SCHEMA,
    ParserPackV14Error,
    read_parser_pack_v14,
)
from conversation_pattern_forge.adapters.parser_pack_v14_normalizer import (
    ParserPackV14Normalizer,
)
from conversation_pattern_forge.atlas.signals import extract_signals
from tests.public.parser_v14_fixture import (
    SNAPSHOT_RELATIVE,
    build_extended_pack,
    read_jsonl,
    write_jsonl,
)


def _copy(root_dir: Path, tmp_path: Path) -> Path:
    destination = tmp_path / "pack"
    shutil.copytree(root_dir / SNAPSHOT_RELATIVE, destination)
    return destination


def _expect_failure(pack: Path, pattern: str) -> None:
    with pytest.raises(ParserPackV14Error, match=pattern):
        read_parser_pack_v14(pack)


def test_official_synthetic_example_validates_read_only_and_normalizes(root_dir: Path):
    pack = root_dir / SNAPSHOT_RELATIVE
    before = {path.relative_to(pack): path.read_bytes() for path in pack.rglob("*") if path.is_file()}
    raw = read_parser_pack_v14(pack)
    corpus = ParserPackV14Normalizer().normalize(raw, source_class="synthetic")
    after = {path.relative_to(pack): path.read_bytes() for path in pack.rglob("*") if path.is_file()}

    assert before == after
    assert raw.manifest.schema_version == PACK_SCHEMA
    assert len(raw.conversations) == 2
    assert len(raw.messages) == 4
    assert len(raw.asset_links) == 1
    assert len(corpus.conversations) == 2
    assert corpus.message_count == 4
    assert corpus.asset_observation_count == 1
    assert all(item.source_class == "synthetic" for item in corpus.conversations)


@pytest.mark.parametrize(
    ("relative", "pattern"),
    [
        ("90_Evidence/messages.jsonl", "missing_required_file"),
        ("90_Evidence/asset_links.jsonl", "missing_required_file"),
    ],
)
def test_missing_required_files_are_rejected(root_dir: Path, tmp_path: Path, relative: str, pattern: str):
    pack = _copy(root_dir, tmp_path)
    (pack / relative).unlink()
    _expect_failure(pack, pattern)


def test_unexpected_evidence_file_and_symlinks_are_rejected(root_dir: Path, tmp_path: Path):
    pack = _copy(root_dir, tmp_path)
    (pack / "90_Evidence/unexpected.jsonl").write_text("", encoding="utf-8")
    _expect_failure(pack, "evidence_file_set_mismatch")

    link = tmp_path / "linked-pack"
    link.symlink_to(root_dir / SNAPSHOT_RELATIVE, target_is_directory=True)
    _expect_failure(link, "unsafe_path")

    pack = _copy(root_dir, tmp_path / "top-level")
    (pack / "undeclared-directory").mkdir()
    _expect_failure(pack, "pack_layout_mismatch")


def test_official_home_is_optional_but_other_root_entries_remain_rejected(
    root_dir: Path, tmp_path: Path
):
    pack = _copy(root_dir, tmp_path / "official-home")
    home = pack / "00_Home.md"
    home.write_text("# Synthetic Parser home\n", encoding="utf-8")
    before = home.read_bytes()

    first = read_parser_pack_v14(pack)
    home.write_text("# Different synthetic navigation only\n", encoding="utf-8")
    second = read_parser_pack_v14(pack)

    assert first.manifest.schema_version == PACK_SCHEMA
    assert before != home.read_bytes()
    assert second.source_hash == first.source_hash
    assert second.file_hashes == first.file_hashes

    unknown = pack / "00_Home-copy.md"
    unknown.write_text("# Not declared by the producer contract\n", encoding="utf-8")
    _expect_failure(pack, "pack_layout_mismatch")

    unknown.unlink()
    home.unlink()
    home.mkdir()
    _expect_failure(pack, "00_Home.md must be a plain file")

    home.rmdir()
    home.symlink_to(pack / "90_Evidence/pack_manifest.json")
    _expect_failure(pack, "unsafe_path")


def test_schema_version_and_closed_envelopes_are_rejected(root_dir: Path, tmp_path: Path):
    pack = _copy(root_dir, tmp_path)
    manifest_path = pack / "90_Evidence/pack_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["schema_version"] = "openai-obsidian-pack-v9"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    _expect_failure(pack, "schema_validation")

    pack = _copy(root_dir, tmp_path / "second")
    messages_path = pack / "90_Evidence/messages.jsonl"
    messages = read_jsonl(messages_path)
    messages[0]["unexpected_envelope_field"] = True
    write_jsonl(messages_path, messages)
    _expect_failure(pack, "schema_validation")


def test_duplicates_orphans_counts_and_branch_links_are_rejected(root_dir: Path, tmp_path: Path):
    cases = []
    duplicate = _copy(root_dir, tmp_path / "duplicate")
    messages_path = duplicate / "90_Evidence/messages.jsonl"
    messages = read_jsonl(messages_path)
    messages[1]["message_id"] = messages[0]["message_id"]
    write_jsonl(messages_path, messages)
    cases.append((duplicate, "duplicate_id"))

    orphan = _copy(root_dir, tmp_path / "orphan")
    messages_path = orphan / "90_Evidence/messages.jsonl"
    messages = read_jsonl(messages_path)
    messages[0]["conversation_id"] = "missing-conversation"
    write_jsonl(messages_path, messages)
    cases.append((orphan, "orphan_message"))

    mismatch = _copy(root_dir, tmp_path / "mismatch")
    conversations_path = mismatch / "90_Evidence/conversations.jsonl"
    conversations = read_jsonl(conversations_path)
    conversations[0]["message_count"] = 999
    write_jsonl(conversations_path, conversations)
    cases.append((mismatch, "count_mismatch"))

    branch = _copy(root_dir, tmp_path / "branch")
    messages_path = branch / "90_Evidence/messages.jsonl"
    messages = read_jsonl(messages_path)
    messages[0]["parent_id"] = "missing-node"
    write_jsonl(messages_path, messages)
    cases.append((branch, "orphan_branch"))

    for pack, pattern in cases:
        _expect_failure(pack, pattern)


def test_open_zones_nullable_ids_roles_content_types_and_branches_are_preserved(
    root_dir: Path, tmp_path: Path
):
    pack = build_extended_pack(root_dir, tmp_path / "extended")
    raw = read_parser_pack_v14(pack)
    corpus = ParserPackV14Normalizer().normalize(raw, source_class="public-contract-test")

    assert [item.source_identity.conversation_id for item in corpus.conversations] == [
        "contract-conversation-alpha",
        "contract-conversation-beta",
    ]
    alpha = corpus.conversations[0]
    branch = next(item for item in alpha.messages if item.source_identity.message_id is None)
    assert branch.source_identity.node_id == "alpha-node-tool-branch"
    assert branch.role == "tool-observation"
    assert branch.content_type == "synthetic/custom"
    assert branch.content == ""
    assert branch.non_text_parts == ({"kind": "synthetic-opaque-part", "value": 7},)
    assert branch.raw_metadata == {"synthetic_open_field": {"nested": True}}
    assert branch.parent_id in {message.message_id for message in alpha.messages}
    assert branch.message_id.startswith("corpus-message-")
    assert "synthetic_open_field" not in json.dumps(branch.to_dict())
    assert "synthetic-opaque-part" not in json.dumps(branch.to_dict())
    assert [message.source_identity.node_id for message in alpha.messages] == sorted(
        message.source_identity.node_id for message in alpha.messages
    )
    asset = alpha.asset_observations[0]
    assert asset.message_id in {message.message_id for message in alpha.messages}
    assert asset.asset_status == "found"
    assert asset.file_role == "attachment"

    beta = corpus.conversations[1]
    nullable_role = next(item for item in beta.messages if item.source_identity.node_id == "beta-node-assistant")
    assert nullable_role.role is None
    assert nullable_role.content_type is None


def test_only_exact_user_role_creates_human_intent(root_dir: Path, tmp_path: Path):
    pack = build_extended_pack(root_dir, tmp_path / "extended")
    corpus = ParserPackV14Normalizer().normalize(
        read_parser_pack_v14(pack), source_class="synthetic"
    )
    alpha = corpus.conversations[0]
    alpha_signals = extract_signals(alpha)
    user = next(message for message in alpha.messages if message.role == "user")
    assert user.evidence_ref in alpha_signals.human_intent_refs

    beta = corpus.conversations[1]
    beta_signals = extract_signals(beta)
    null_role = next(message for message in beta.messages if message.role is None)
    assert "Create" in null_role.content
    assert null_role.evidence_ref not in beta_signals.human_intent_refs


def test_concurrent_mutation_is_detected(root_dir: Path, tmp_path: Path, monkeypatch):
    pack = _copy(root_dir, tmp_path)
    original = reader_module._read_jsonl
    mutated = False

    def mutate_after_first_read(*args, **kwargs):
        nonlocal mutated
        records = original(*args, **kwargs)
        if not mutated:
            audit = pack / "90_Evidence/parse_audit.json"
            audit.write_text(audit.read_text(encoding="utf-8") + " ", encoding="utf-8")
            mutated = True
        return records

    monkeypatch.setattr(reader_module, "_read_jsonl", mutate_after_first_read)
    _expect_failure(pack, "source_changed")


def test_line_order_is_semantically_invariant(root_dir: Path, tmp_path: Path):
    first = _copy(root_dir, tmp_path / "first")
    second = _copy(root_dir, tmp_path / "second")
    for name in ("conversations.jsonl", "messages.jsonl", "asset_links.jsonl"):
        path = second / "90_Evidence" / name
        write_jsonl(path, list(reversed(read_jsonl(path))))
    first_raw = read_parser_pack_v14(first)
    second_raw = read_parser_pack_v14(second)
    assert first_raw.source_hash == second_raw.source_hash
    assert ParserPackV14Normalizer().normalize(first_raw, source_class="synthetic") == ParserPackV14Normalizer().normalize(
        second_raw, source_class="synthetic"
    )


def test_reader_source_contains_no_20_files_payload_opening():
    source = Path(__file__).resolve().parents[2] / "src/conversation_pattern_forge/adapters/parser_pack_v14.py"
    text = source.read_text(encoding="utf-8")
    assert "20_Files" in text  # documented boundary
    assert 'root / "20_Files"' not in text
    assert ".rglob" not in text.split("def read_parser_pack_v14", 1)[1]
