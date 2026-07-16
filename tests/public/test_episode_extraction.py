import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_episode_rules_require_resolvable_bounds_and_no_llm_segmentation():
    rules = json.loads((ROOT / "configs/segmentation_rules.v1.json").read_text())
    assert rules["requires_resolvable_message_bounds"] is True
    assert rules["llm_segmentation_allowed"] is False
