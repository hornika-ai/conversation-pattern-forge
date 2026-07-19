import json
from dataclasses import replace

import pytest

from conversation_pattern_forge.adapters.parser_pack_v5 import (
    ADAPTER_VERSION,
    adapt_public_parser_shaped_pack,
)
from conversation_pattern_forge.adapters.schema_guard import validate_project_schema
from conversation_pattern_forge.discovery.corpus_analysis_approval import (
    approve_complete_synthetic_corpus,
)
from conversation_pattern_forge.privacy.frozen_slice import freeze_approved_corpus


def _pack(root_dir):
    return adapt_public_parser_shaped_pack(
        root_dir / "fixtures/synthetic/parser_pattern_discovery_pack"
    )


def test_corpus_analysis_approval_is_local_only_complete_and_schema_valid(root_dir):
    pack = _pack(root_dir)
    approval = approve_complete_synthetic_corpus(
        pack, approved_at="2026-07-19T00:00:00Z"
    )
    schema = json.loads(
        (root_dir / "schemas/corpus_analysis_approval.schema.json").read_text()
    )

    assert approval.scope == "all_conversations"
    assert approval.permissions.approved_for_local_analysis is True
    assert approval.permissions.approved_for_model_processing is False
    assert approval.permissions.approved_for_public_demo is False
    assert approval.permissions.approved_for_repository is False
    assert approval.verify_hash()
    approval.verify_pack(pack)
    validate_project_schema(approval.to_dict(), schema)


def test_approval_and_pack_lineage_tampering_fail_closed(root_dir):
    pack = _pack(root_dir)
    approval = approve_complete_synthetic_corpus(
        pack, approved_at="2026-07-19T00:00:00Z"
    )

    with pytest.raises(ValueError, match="hash mismatch"):
        replace(approval, pack_source_hash="sha256:" + "0" * 64)
    mismatched_pack = replace(pack, source_hash="sha256:" + "1" * 64)
    with pytest.raises(ValueError, match="does not match"):
        approval.verify_pack(mismatched_pack)


def test_freeze_retains_every_conversation_and_detects_tampering(root_dir):
    pack = _pack(root_dir)
    approval = approve_complete_synthetic_corpus(
        pack, approved_at="2026-07-19T00:00:00Z"
    )
    frozen = freeze_approved_corpus(
        pack,
        approval,
        adapter_version=ADAPTER_VERSION,
        redaction_version="not_applicable_synthetic_v1",
    )

    assert len(frozen.records) == len(pack.conversations)
    assert [item["pseudonymous_conversation_id"] for item in frozen.records] == sorted(
        item.conversation_id for item in pack.conversations
    )
    assert all("candidate_id" not in item for item in frozen.records)
    assert frozen.verify_hash()

    changed = dict(frozen.records[0])
    changed["source_class"] = "tampered"
    tampered = replace(frozen, records=(changed, *frozen.records[1:]))
    assert tampered.verify_hash() is False
