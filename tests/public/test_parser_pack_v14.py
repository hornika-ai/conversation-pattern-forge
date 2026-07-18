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


def _conversation_row(records: list[dict], conversation_id: str) -> dict:
    return next(record for record in records if record["conversation_id"] == conversation_id)


def _message_row(records: list[dict], conversation_id: str, node_id: str) -> dict:
    return next(
        record
        for record in records
        if record["conversation_id"] == conversation_id and record["node_id"] == node_id
    )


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
    assert raw.conversation_note_locator.state == "emitted"
    assert raw.conversation_note_locator.record_count == 2
    assert len(raw.conversation_note_locators) == 2
    assert len(corpus.conversations) == 2
    assert corpus.message_count == 4
    assert corpus.asset_observation_count == 1
    assert all(item.source_class == "synthetic" for item in corpus.conversations)


def test_note_locator_not_emitted_state_is_explicit(root_dir: Path, tmp_path: Path):
    pack = _copy(root_dir, tmp_path)
    locator = pack / "40_Views/conversation_note_locators.jsonl"
    locator.unlink()
    manifest_path = pack / "90_Evidence/pack_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["navigation"]["conversation_note_locator"] = {
        "state": "not_emitted",
        "relative_path": None,
        "record_count": 0,
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    raw = read_parser_pack_v14(pack)
    assert raw.conversation_note_locator.state == "not_emitted"
    assert raw.conversation_note_locator.relative_path is None
    assert raw.conversation_note_locator.record_count == 0
    assert raw.conversation_note_locators == ()


@pytest.mark.parametrize(
    ("descriptor", "remove_locator", "pattern"),
    [
        (
            {
                "state": "emitted",
                "relative_path": "40_Views/wrong.jsonl",
                "record_count": 2,
            },
            False,
            "invalid_locator_descriptor",
        ),
        (
            {
                "state": "not_emitted",
                "relative_path": "40_Views/conversation_note_locators.jsonl",
                "record_count": 0,
            },
            True,
            "invalid_locator_descriptor",
        ),
        (
            {"state": "not_emitted", "relative_path": None, "record_count": 0},
            False,
            "unexpected_locator_file",
        ),
    ],
)
def test_note_locator_descriptor_states_are_cross_checked(
    root_dir: Path,
    tmp_path: Path,
    descriptor: dict,
    remove_locator: bool,
    pattern: str,
):
    pack = _copy(root_dir, tmp_path)
    if remove_locator:
        (pack / "40_Views/conversation_note_locators.jsonl").unlink()
    manifest_path = pack / "90_Evidence/pack_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["navigation"]["conversation_note_locator"] = descriptor
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    _expect_failure(pack, pattern)


def test_emitted_note_locator_file_must_be_plain_and_present(
    root_dir: Path, tmp_path: Path
):
    missing = _copy(root_dir, tmp_path / "missing")
    (missing / "40_Views/conversation_note_locators.jsonl").unlink()
    _expect_failure(missing, "missing_required_file")

    directory = _copy(root_dir, tmp_path / "directory")
    locator = directory / "40_Views/conversation_note_locators.jsonl"
    locator.unlink()
    locator.mkdir()
    _expect_failure(directory, "missing_required_file")

    linked = _copy(root_dir, tmp_path / "linked")
    locator = linked / "40_Views/conversation_note_locators.jsonl"
    backup = linked / "40_Views/locator-records.txt"
    locator.rename(backup)
    locator.symlink_to(backup)
    _expect_failure(linked, "missing_required_file")


@pytest.mark.parametrize(
    ("mutation", "pattern"),
    [
        ("missing", "locator_conversation_mismatch"),
        ("extra", "locator_conversation_mismatch"),
        ("duplicate_id", "duplicate_locator"),
        ("duplicate_path", "duplicate_locator"),
        ("count", "locator_count_mismatch"),
    ],
)
def test_note_locator_records_are_exact_unique_and_counted(
    root_dir: Path, tmp_path: Path, mutation: str, pattern: str
):
    pack = _copy(root_dir, tmp_path)
    locator_path = pack / "40_Views/conversation_note_locators.jsonl"
    records = read_jsonl(locator_path)
    if mutation == "missing":
        records.pop()
    elif mutation == "extra":
        records.append(
            {
                "conversation_id": "contract-conversation-unknown",
                "relative_note_path": "10_Conversations/2000/01/unknown.md",
            }
        )
    elif mutation == "duplicate_id":
        records[1]["conversation_id"] = records[0]["conversation_id"]
    elif mutation == "duplicate_path":
        records[1]["relative_note_path"] = records[0]["relative_note_path"]
    manifest_path = pack / "90_Evidence/pack_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if mutation in {"missing", "extra"}:
        manifest["navigation"]["conversation_note_locator"]["record_count"] = len(records)
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    elif mutation == "count":
        manifest["navigation"]["conversation_note_locator"]["record_count"] = 999
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    write_jsonl(locator_path, records)
    _expect_failure(pack, pattern)


@pytest.mark.parametrize(
    "unsafe_path",
    [
        "/absolute/note.md",
        "10_Conversations/../note.md",
        "10_Conversations/./note.md",
        "10_Conversations//note.md",
        "10_Conversations\\note.md",
        "10_Conversations/control\nheading.md",
        "10_Conversations/note.txt",
    ],
)
def test_note_locator_paths_fail_closed(root_dir: Path, tmp_path: Path, unsafe_path: str):
    pack = _copy(root_dir, tmp_path)
    locator_path = pack / "40_Views/conversation_note_locators.jsonl"
    records = read_jsonl(locator_path)
    records[0]["relative_note_path"] = unsafe_path
    write_jsonl(locator_path, records)
    _expect_failure(pack, "invalid_locator_path")


def test_note_locator_record_envelope_is_closed(root_dir: Path, tmp_path: Path):
    pack = _copy(root_dir, tmp_path)
    locator_path = pack / "40_Views/conversation_note_locators.jsonl"
    records = read_jsonl(locator_path)
    records[0]["unexpected"] = "synthetic"
    write_jsonl(locator_path, records)
    _expect_failure(pack, "schema_validation")


def test_producer_valid_special_characters_pass_locator_layer(
    root_dir: Path, tmp_path: Path
):
    pack = _copy(root_dir, tmp_path)
    baseline = read_parser_pack_v14(pack)
    old_path = pack / "10_Conversations/2000/01/2000-01-01 - Synthetic alpha.md"
    relative = "10_Conversations/2000/01/2000-01-01 - C# [draft] | branch^note.md"
    old_path.rename(pack.joinpath(*Path(relative).parts))
    locator_path = pack / "40_Views/conversation_note_locators.jsonl"
    records = read_jsonl(locator_path)
    records[0]["relative_note_path"] = relative
    write_jsonl(locator_path, records)

    raw = read_parser_pack_v14(pack)
    assert raw.conversation_note_locators[0].relative_note_path == relative
    assert raw.source_hash == baseline.source_hash
    assert raw.file_hashes == baseline.file_hashes


def test_note_locator_target_directory_and_symlink_are_rejected(
    root_dir: Path, tmp_path: Path
):
    directory_pack = _copy(root_dir, tmp_path / "directory")
    note = directory_pack / "10_Conversations/2000/01/2000-01-01 - Synthetic alpha.md"
    note.unlink()
    note.mkdir()
    _expect_failure(directory_pack, "unsafe_locator_target")

    symlink_pack = _copy(root_dir, tmp_path / "symlink")
    note = symlink_pack / "10_Conversations/2000/01/2000-01-01 - Synthetic alpha.md"
    backup = note.with_name("synthetic-alpha-target.md")
    note.rename(backup)
    note.symlink_to(backup)
    _expect_failure(symlink_pack, "unsafe_locator_target")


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


def test_duplicates_orphans_and_counts_are_rejected(root_dir: Path, tmp_path: Path):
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

    for pack, pattern in cases:
        _expect_failure(pack, pattern)


def test_non_message_surface_branch_references_are_opaque_scoped_and_deterministic(
    root_dir: Path, tmp_path: Path
):
    pack = _copy(root_dir, tmp_path / "opaque-branches")
    messages_path = pack / "90_Evidence/messages.jsonl"
    messages = read_jsonl(messages_path)
    alpha_user = _message_row(
        messages, "contract-conversation-alpha", "alpha-node-user"
    )
    alpha_assistant = _message_row(
        messages, "contract-conversation-alpha", "alpha-node-assistant"
    )
    beta_user = _message_row(messages, "contract-conversation-beta", "beta-node-user")
    shared_target = "synthetic-non-message-surface-shared"
    second_target = "synthetic-non-message-surface-second"

    alpha_user["parent_id"] = shared_target
    alpha_assistant["child_ids"] = [shared_target, second_target]
    beta_user["parent_id"] = shared_target
    write_jsonl(messages_path, messages)

    raw = read_parser_pack_v14(pack)
    raw_alpha_user = next(
        message
        for message in raw.messages
        if message.conversation_id == "contract-conversation-alpha"
        and message.node_id == "alpha-node-user"
    )
    raw_alpha_assistant = next(
        message
        for message in raw.messages
        if message.conversation_id == "contract-conversation-alpha"
        and message.node_id == "alpha-node-assistant"
    )
    assert raw_alpha_user.parent_id == shared_target
    assert raw_alpha_assistant.child_ids == (shared_target, second_target)

    first = ParserPackV14Normalizer().normalize(
        raw, source_class="public-contract-test"
    )
    second = ParserPackV14Normalizer().normalize(
        raw, source_class="public-contract-test"
    )
    assert first == second
    assert first.content_hash == second.content_hash
    assert first.message_count == len(messages)

    alpha = next(
        conversation
        for conversation in first.conversations
        if conversation.source_identity.conversation_id == "contract-conversation-alpha"
    )
    beta = next(
        conversation
        for conversation in first.conversations
        if conversation.source_identity.conversation_id == "contract-conversation-beta"
    )
    normalized_alpha_user = next(
        message
        for message in alpha.messages
        if message.source_identity.node_id == "alpha-node-user"
    )
    normalized_alpha_assistant = next(
        message
        for message in alpha.messages
        if message.source_identity.node_id == "alpha-node-assistant"
    )
    normalized_beta_user = next(
        message
        for message in beta.messages
        if message.source_identity.node_id == "beta-node-user"
    )
    real_message_ids = {
        message.message_id
        for conversation in first.conversations
        for message in conversation.messages
    }

    shared_alpha_ref = normalized_alpha_user.parent_id
    assert shared_alpha_ref is not None
    assert shared_alpha_ref.startswith("corpus-mapping-node-ref-")
    assert normalized_alpha_assistant.child_ids[0] == shared_alpha_ref
    assert normalized_alpha_assistant.child_ids[1].startswith(
        "corpus-mapping-node-ref-"
    )
    assert normalized_alpha_assistant.child_ids[1] != shared_alpha_ref
    assert normalized_beta_user.parent_id != shared_alpha_ref
    assert normalized_beta_user.parent_id.startswith("corpus-mapping-node-ref-")
    assert all(
        reference not in real_message_ids
        for reference in normalized_alpha_assistant.child_ids
    )
    assert shared_alpha_ref not in real_message_ids

    # Existing message-bearing relations still resolve to real CorpusMessage IDs.
    assert normalized_alpha_user.child_ids == (normalized_alpha_assistant.message_id,)
    assert normalized_alpha_assistant.parent_id == normalized_alpha_user.message_id

    serialized = json.dumps(
        [conversation.to_dict() for conversation in first.conversations],
        sort_keys=True,
    )
    assert shared_target not in serialized
    assert second_target not in serialized
    assert len(alpha.messages) == 2
    assert len(beta.messages) == 2


def test_message_identity_is_scoped_by_conversation_and_assets_resolve_scoped_pairs(
    root_dir: Path, tmp_path: Path
):
    pack = _copy(root_dir, tmp_path / "scoped-identity")
    evidence = pack / "90_Evidence"
    messages = read_jsonl(evidence / "messages.jsonl")
    alpha_user = _message_row(
        messages, "contract-conversation-alpha", "alpha-node-user"
    )
    beta_user = _message_row(messages, "contract-conversation-beta", "beta-node-user")
    beta_assistant = _message_row(
        messages, "contract-conversation-beta", "beta-node-assistant"
    )

    beta_user["message_id"] = alpha_user["message_id"]
    beta_user["node_id"] = alpha_user["node_id"]
    beta_assistant["parent_id"] = alpha_user["node_id"]
    write_jsonl(evidence / "messages.jsonl", messages)

    assets = read_jsonl(evidence / "asset_links.jsonl")
    beta_asset = dict(assets[0])
    beta_asset["asset_ref_id"] = "contract-beta-shared-message-asset"
    beta_asset["conversation_id"] = "contract-conversation-beta"
    beta_asset["message_id"] = alpha_user["message_id"]
    assets.append(beta_asset)
    write_jsonl(evidence / "asset_links.jsonl", assets)

    conversations = read_jsonl(evidence / "conversations.jsonl")
    _conversation_row(conversations, "contract-conversation-beta")["file_reference_count"] = 1
    write_jsonl(evidence / "conversations.jsonl", conversations)

    corpus = ParserPackV14Normalizer().normalize(
        read_parser_pack_v14(pack), source_class="public-contract-test"
    )
    alpha = next(
        conversation
        for conversation in corpus.conversations
        if conversation.source_identity.conversation_id == "contract-conversation-alpha"
    )
    beta = next(
        conversation
        for conversation in corpus.conversations
        if conversation.source_identity.conversation_id == "contract-conversation-beta"
    )
    alpha_user_message = next(
        message for message in alpha.messages if message.source_identity.node_id == "alpha-node-user"
    )
    beta_user_message = next(
        message for message in beta.messages if message.source_identity.node_id == "alpha-node-user"
    )
    assert alpha_user_message.message_id != beta_user_message.message_id
    assert beta.asset_observations[0].message_id == beta_user_message.message_id


def test_duplicate_scoped_message_or_node_identity_is_rejected(root_dir: Path, tmp_path: Path):
    duplicate_message = _copy(root_dir, tmp_path / "duplicate-message")
    messages_path = duplicate_message / "90_Evidence/messages.jsonl"
    messages = read_jsonl(messages_path)
    messages[1]["message_id"] = messages[0]["message_id"]
    write_jsonl(messages_path, messages)
    _expect_failure(duplicate_message, "duplicate_id")

    duplicate_node = _copy(root_dir, tmp_path / "duplicate-node")
    messages_path = duplicate_node / "90_Evidence/messages.jsonl"
    messages = read_jsonl(messages_path)
    messages[0]["message_id"] = None
    messages[1]["message_id"] = None
    messages[1]["node_id"] = messages[0]["node_id"]
    write_jsonl(messages_path, messages)
    _expect_failure(duplicate_node, "duplicate_id")


def test_distinct_scoped_node_fallbacks_are_valid_when_message_ids_are_null(
    root_dir: Path, tmp_path: Path
):
    pack = _copy(root_dir, tmp_path / "null-fallbacks")
    evidence = pack / "90_Evidence"
    messages = read_jsonl(evidence / "messages.jsonl")
    for message in messages:
        if message["conversation_id"] == "contract-conversation-alpha":
            message["message_id"] = None
    write_jsonl(evidence / "messages.jsonl", messages)

    assets = read_jsonl(evidence / "asset_links.jsonl")
    assets[0]["message_id"] = None
    write_jsonl(evidence / "asset_links.jsonl", assets)

    raw = read_parser_pack_v14(pack)
    alpha_fallbacks = [
        message
        for message in raw.messages
        if message.conversation_id == "contract-conversation-alpha" and message.message_id is None
    ]
    assert len(alpha_fallbacks) == 2
    assert len({message.node_id for message in alpha_fallbacks}) == 2


def test_dependent_rows_reject_message_ids_found_only_in_another_conversation(
    root_dir: Path, tmp_path: Path
):
    pack = _copy(root_dir, tmp_path / "wrong-scoped-asset")
    evidence = pack / "90_Evidence"
    assets = read_jsonl(evidence / "asset_links.jsonl")
    assets[0]["conversation_id"] = "contract-conversation-beta"
    write_jsonl(evidence / "asset_links.jsonl", assets)

    conversations = read_jsonl(evidence / "conversations.jsonl")
    _conversation_row(conversations, "contract-conversation-alpha")["file_reference_count"] = 0
    _conversation_row(conversations, "contract-conversation-beta")["file_reference_count"] = 1
    write_jsonl(evidence / "conversations.jsonl", conversations)

    _expect_failure(pack, "orphan_asset")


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


def test_concurrent_locator_mutation_is_detected(
    root_dir: Path, tmp_path: Path, monkeypatch
):
    pack = _copy(root_dir, tmp_path)
    original = reader_module._read_jsonl
    mutated = False

    def mutate_during_locator_read(path, *args, **kwargs):
        nonlocal mutated
        records = original(path, *args, **kwargs)
        if path.name == "conversation_note_locators.jsonl" and not mutated:
            path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
            mutated = True
        return records

    monkeypatch.setattr(reader_module, "_read_jsonl", mutate_during_locator_read)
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
