import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_neutral_export_contract_preserves_lineage_versions_and_decisions():
    schema = json.loads((ROOT / "schemas/neutral_export_manifest.schema.json").read_text())
    required = set(schema["required"])
    assert {"evidence_lineage", "review_decision_ids", "schema_versions", "content_hashes"}.issubset(required)
    assert schema["properties"]["contains_private_data"]["const"] is False
