import hashlib
import json
import subprocess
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
    assert manifest["contract_version"] == "1.0.2"
    assert manifest["contract_bundle_version"] == "1.0.2"
    assert manifest["pack_schema"] == "openai-obsidian-pack-v1.4"
    assert manifest["generated_from_source"] is True
    layout = json.loads((snapshot / "pack-layout.json").read_text(encoding="utf-8"))
    assert layout["optional_files"] == manifest["optional_files"]
    assert layout["optional_files"].count("00_Home.md") == 1
    assert layout["optional_root_navigation_files"] == ["00_Home.md"]
    for relative, expected in manifest["file_hashes"].items():
        assert hashlib.sha256((snapshot / relative).read_bytes()).hexdigest() == expected


def test_snapshot_provenance_anchors_byte_identical_upstream_bundle(
    root_dir: Path,
):
    provenance = json.loads(
        (root_dir / "contracts/upstream/parser/openai-obsidian-pack-v1.4.provenance.json").read_text(
            encoding="utf-8"
        )
    )
    assert provenance == {
        "contract_bundle_version": "1.0.2",
        "contract_manifest_sha256": CONTRACT_MANIFEST_SHA256,
        "generated_from_source": True,
        "imported_for": "public consumer normalization tests",
        "pack_schema": "openai-obsidian-pack-v1.4",
        "producer_reproducibility": "clean-commit-verified",
        "provenance_status": "public-committed-upstream-contract",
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


def test_official_navigation_and_conversation_notes_are_manifest_declared(root_dir: Path):
    snapshot = contract_snapshot_root()
    manifest = verify_contract_snapshot(snapshot)
    expected = {
        "synthetic-example/pack/00_Home.md",
        "synthetic-example/pack/10_Conversations/2000/01/2000-01-01 - Synthetic alpha.md",
        "synthetic-example/pack/10_Conversations/2000/01/2000-01-01 - Synthetic beta.md",
        "synthetic-example/pack/40_Views/conversation_note_locators.jsonl",
        "conversation-note-locator.schema.json",
    }
    assert expected.issubset(manifest["file_hashes"])
    assert all((snapshot / relative).is_file() for relative in expected)


def test_generated_markdown_hard_break_exception_is_exact_and_narrow(root_dir: Path):
    snapshot = contract_snapshot_root()
    notes = sorted((snapshot / "synthetic-example/pack/10_Conversations").rglob("*.md"))
    hard_breaks = {
        note.relative_to(snapshot).as_posix(): [
            number
            for number, line in enumerate(note.read_bytes().splitlines(), start=1)
            if line.endswith(b"  ")
        ]
        for note in notes
    }
    assert hard_breaks == {
        "synthetic-example/pack/10_Conversations/2000/01/2000-01-01 - Synthetic alpha.md": [44],
        "synthetic-example/pack/10_Conversations/2000/01/2000-01-01 - Synthetic beta.md": [44],
    }

    checked = subprocess.run(
        [
            "git",
            "check-attr",
            "whitespace",
            "--",
            *(str(note.relative_to(root_dir)) for note in notes),
            "src/conversation_pattern_forge/adapters/parser_pack_v14.py",
            "tests/public/test_parser_v14_contract_snapshot.py",
        ],
        cwd=root_dir,
        text=True,
        capture_output=True,
        check=True,
    ).stdout.splitlines()
    assert all(line.endswith("whitespace: unset") for line in checked[:2])
    assert all(line.endswith("whitespace: unspecified") for line in checked[2:])
