import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_recurrence_requires_distinct_conversations_and_recorded_thresholds():
    policy = json.loads((ROOT / "configs/detection_policy.v1.json").read_text())
    assert policy["minimum_distinct_conversations"] >= 2
    assert policy["minimum_shared_dimensions"] >= 2
    assert 0 < policy["pattern_similarity_threshold"] <= 1
