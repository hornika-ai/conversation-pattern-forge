import json
from pathlib import Path

from conversation_pattern_forge.core.episodes import extract_episodes
from conversation_pattern_forge.privacy.frozen_slice import FrozenEvidenceSlice
from conversation_pattern_forge.serialization import canonical_hash


ROOT = Path(__file__).resolve().parents[2]


def test_episode_rules_require_resolvable_bounds_and_no_llm_segmentation():
    rules = json.loads((ROOT / "configs/segmentation_rules.v1.json").read_text())
    assert rules["requires_resolvable_message_bounds"] is True
    assert rules["llm_segmentation_allowed"] is False


def test_new_distinct_user_intent_closes_previous_episode():
    record_without_hash = {
        "pseudonymous_conversation_id": "syn-conv-boundary",
        "fixture_version": "1.0.0",
        "source_class": "synthetic",
        "candidate_id": "candidate-syn-conv-boundary",
        "candidate_hash": "sha256:" + "1" * 64,
        "candidate_cluster_id": "cluster-synthetic-boundary",
        "corpus_approval_id": "approval-synthetic-boundary",
        "evidence_refs": ["syn-conv-boundary/u1", "syn-conv-boundary/u2"],
        "messages": [
            {"message_ref": "u1", "role": "user", "text": "Create a video plan."},
            {"message_ref": "a1", "role": "assistant", "text": "I will draft the plan."},
            {"message_ref": "u2", "role": "user", "text": "Compare prompt options."},
            {"message_ref": "a2", "role": "assistant", "text": "I will compare them."},
        ],
        "provenance_statement": "Synthetic contract test only.",
    }
    record = {**record_without_hash, "record_hash": canonical_hash(record_without_hash)}
    base = {
        "slice_id": "slice-synthetic-boundary",
        "version": 1,
        "source_pack_hash": "sha256:" + "2" * 64,
        "adapter_version": "synthetic-test/1.0.0",
        "redaction_version": "not_applicable_synthetic_v1",
        "corpus_approval_id": "approval-synthetic-boundary",
        "records": [record],
    }
    frozen = FrozenEvidenceSlice.from_dict({**base, "slice_hash": canonical_hash(base)})

    episodes = extract_episodes(frozen, segmentation_version="1.0.0")

    assert len(episodes) == 2
    assert episodes[0].message_refs == ("u1", "a1")
    assert episodes[0].observed_features["boundary_end_reason"] == "new_distinct_user_intent"
    assert episodes[1].message_refs == ("u2", "a2")
    assert episodes[1].observed_features["boundary_end_reason"] == "conversation_end"
