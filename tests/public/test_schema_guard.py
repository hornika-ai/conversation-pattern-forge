import json
from pathlib import Path

from conversation_pattern_forge.adapters.schema_guard import missing_metadata_fields, validate_project_schema
from conversation_pattern_forge.milestone import run_first_milestone
from conversation_pattern_forge.schema_examples import representative_schema_objects


ROOT = Path(__file__).resolve().parents[2]


def test_all_json_and_json_schemas_are_syntactically_valid():
    for path in ROOT.rglob("*.json"):
        json.loads(path.read_text(encoding="utf-8"))


def test_schemas_declare_draft_title_and_type():
    for path in (ROOT / "schemas").glob("*.schema.json"):
        schema = json.loads(path.read_text(encoding="utf-8"))
        assert schema["$schema"].endswith("2020-12/schema")
        assert schema["title"]
        assert schema["type"] == "object"


def test_versioned_configs_and_static_profiles():
    for path in (ROOT / "configs").glob("*.json"):
        assert json.loads(path.read_text(encoding="utf-8"))["version"]
    for path in (ROOT / "reference_profiles").glob("*.json"):
        profile = json.loads(path.read_text(encoding="utf-8"))
        assert profile["status"] == "static_reference_only"
        assert profile["runtime_access_required"] is False


def test_minimal_v5_metadata_guard():
    assert missing_metadata_fields({"pack_schema": "v5", "pack_id": "p", "conversation_count": 0, "message_count": 0}) == set()
    assert "message_count" in missing_metadata_fields({"pack_schema": "v5", "pack_id": "p", "conversation_count": 0})


def test_every_schema_accepts_one_representative_synthetic_contract_object():
    result = run_first_milestone(ROOT)
    examples = representative_schema_objects(ROOT, result)
    schema_paths = sorted((ROOT / "schemas").glob("*.schema.json"))

    assert set(examples) == {path.name for path in schema_paths}
    for path in schema_paths:
        schema = json.loads(path.read_text(encoding="utf-8"))
        validate_project_schema(examples[path.name], schema)
