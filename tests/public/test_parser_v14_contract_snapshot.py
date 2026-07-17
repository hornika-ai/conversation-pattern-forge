import hashlib
import json
from pathlib import Path

from conversation_pattern_forge.adapters.parser_pack_v14 import (
    CONTRACT_MANIFEST_SHA256,
    UPSTREAM_COMMIT,
    contract_snapshot_root,
    verify_contract_snapshot,
)


def test_pinned_snapshot_manifest_and_every_declared_hash_are_integral(root_dir: Path):
    snapshot = contract_snapshot_root()
    manifest_path = snapshot / "contract-manifest.json"
    assert hashlib.sha256(manifest_path.read_bytes()).hexdigest() == CONTRACT_MANIFEST_SHA256
    manifest = verify_contract_snapshot(snapshot)
    assert manifest["contract_version"] == "1.0.0"
    assert manifest["pack_schema"] == "openai-obsidian-pack-v1.4"
    assert manifest["generated_from_source"] is True
    for relative, expected in manifest["file_hashes"].items():
        assert hashlib.sha256((snapshot / relative).read_bytes()).hexdigest() == expected


def test_snapshot_provenance_anchors_byte_identity_without_runtime_upstream_access(
    root_dir: Path,
):
    provenance = json.loads(
        (root_dir / "contracts/upstream/parser/openai-obsidian-pack-v1.4.provenance.json").read_text(
            encoding="utf-8"
        )
    )
    assert provenance == {
        "contract_bundle_version": "1.0.0",
        "contract_manifest_sha256": CONTRACT_MANIFEST_SHA256,
        "imported_for": "public consumer normalization tests",
        "pack_schema": "openai-obsidian-pack-v1.4",
        "upstream_commit": UPSTREAM_COMMIT,
        "upstream_project": "Parsing",
    }
    assert "/Users/" not in json.dumps(provenance)
    assert "WorkspaceIA/labs/Parsing" not in json.dumps(provenance)


def test_normal_contract_verification_has_no_dependency_on_parsing_worktree():
    source = Path(__file__).resolve().parents[2] / "src/conversation_pattern_forge/adapters/parser_pack_v14.py"
    text = source.read_text(encoding="utf-8")
    assert "WorkspaceIA/labs/Parsing" not in text
    assert "git -C" not in text
    assert verify_contract_snapshot()["synthetic_example_path"] == "synthetic-example/pack"
