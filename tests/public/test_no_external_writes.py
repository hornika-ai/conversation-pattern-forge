import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_promotion_policy_disables_external_writes():
    policy = json.loads((ROOT / "configs/promotion_policy.v1.json").read_text())
    assert policy["mode"] == "preview_only"
    assert policy["automatic_external_writes"] is False
