import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_cluster_threshold_and_tie_breaker_are_explicit():
    policy = json.loads((ROOT / "configs/detection_policy.v1.json").read_text())
    assert policy["candidate_cluster_threshold"] == 0.58
    assert policy["tie_breaker"] == "pseudonymous_conversation_id_ascending"
