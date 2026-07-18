import hashlib
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

from conversation_pattern_forge.privacy.sharing_policy import public_source_allowed, safe_demo_mode_enabled


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("privacy_scanner", ROOT / "scripts/check_no_private_data.py")
SCANNER = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(SCANNER)


def test_safe_demo_mode_is_enabled_by_default(monkeypatch):
    monkeypatch.delenv("SAFE_DEMO_MODE", raising=False)
    assert safe_demo_mode_enabled() is True


def test_public_source_policy_is_strict():
    assert public_source_allowed("synthetic", "synthetic_public_fixture")
    assert not public_source_allowed("explicitly_approved", "approved_for_local_analysis")
    assert public_source_allowed("explicitly_approved", "approved_for_repository")


def test_scanner_rejects_personal_identifier_in_public_fixture(tmp_path):
    dataset_dir = tmp_path / "fixtures" / "synthetic"
    dataset_dir.mkdir(parents=True)
    private_example = "person" + "@" + "example.invalid"
    payload = json.dumps({"contact": private_example}) + "\n"
    data_path = dataset_dir / "unsafe.jsonl"
    data_path.write_text(payload, encoding="utf-8")
    digest = "sha256:" + hashlib.sha256(data_path.read_bytes()).hexdigest()
    manifest = {
        "dataset_id": "negative-test",
        "source_class": "synthetic",
        "redaction_version": "test",
        "approval_status": "synthetic_public_fixture",
        "approved_at": "2026-07-16T00:00:00Z",
        "content_hashes": {"unsafe.jsonl": digest},
        "restrictions_of_use": ["negative_test_only"],
    }
    (dataset_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert any("personal identifier" in error for error in SCANNER.scan_repository(tmp_path))


def test_scanner_rejects_symlink(tmp_path):
    target = tmp_path / "target.txt"
    target.write_text("synthetic", encoding="utf-8")
    (tmp_path / "link.txt").symlink_to(target)
    assert any("symlink forbidden" in error for error in SCANNER.scan_repository(tmp_path))


def test_scanner_ignores_venv_symlinks_excluded_by_git(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text(".venv/\n", encoding="utf-8")
    target = tmp_path / "synthetic-python"
    target.write_text("synthetic", encoding="utf-8")
    venv_bin = tmp_path / ".venv/bin"
    venv_bin.mkdir(parents=True)
    (venv_bin / "python").symlink_to(target)

    assert not any(".venv" in error for error in SCANNER.scan_repository(tmp_path))


def test_scanner_rejects_secret_and_personal_path(tmp_path):
    secret = "sk" + "-" + ("A" * 24)
    personal_path = "/" + "Users" + "/private-account/private-pack"
    (tmp_path / "unsafe.md").write_text(f"{secret}\n{personal_path}\n", encoding="utf-8")
    errors = SCANNER.scan_repository(tmp_path)
    assert any("possible secret" in error for error in errors)
    assert any("absolute personal path" in error for error in errors)


def test_scanner_rejects_known_export_filename(tmp_path):
    forbidden_name = "conversations" + ".jsonl"
    (tmp_path / forbidden_name).write_text("{}\n", encoding="utf-8")
    assert any("known private export filename" in error for error in SCANNER.scan_repository(tmp_path))


def test_scanner_trusts_only_the_exact_pinned_contract_file_set(tmp_path):
    relative = Path("contracts/upstream/parser/openai-obsidian-pack-v1.4")
    destination = tmp_path / relative
    shutil.copytree(ROOT / relative, destination)
    shutil.copy2(
        ROOT / "contracts/upstream/parser/openai-obsidian-pack-v1.4.provenance.json",
        tmp_path / "contracts/upstream/parser/openai-obsidian-pack-v1.4.provenance.json",
    )
    field_name = "source" + "_archive_path"
    (destination / "unexpected.json").write_text(
        json.dumps({field_name: "synthetic-but-not-declared"}), encoding="utf-8"
    )
    errors = SCANNER.scan_repository(tmp_path)
    assert any("possible private Parser identifier" in error for error in errors)


def test_scanner_rejects_stale_parser_contract_provenance_pin(tmp_path):
    relative = Path("contracts/upstream/parser/openai-obsidian-pack-v1.4")
    destination = tmp_path / relative
    shutil.copytree(ROOT / relative, destination)
    provenance_target = (
        tmp_path / "contracts/upstream/parser/openai-obsidian-pack-v1.4.provenance.json"
    )
    provenance_target.parent.mkdir(parents=True, exist_ok=True)
    provenance = json.loads(
        (
            ROOT
            / "contracts/upstream/parser/openai-obsidian-pack-v1.4.provenance.json"
        ).read_text(encoding="utf-8")
    )
    provenance["upstream_commit"] = "0" * 40
    provenance_target.write_text(json.dumps(provenance), encoding="utf-8")

    errors = SCANNER.scan_repository(tmp_path)
    assert any("known private export filename" in error for error in errors)


def test_gitignore_contains_deny_by_default_boundaries():
    rules = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for expected in ("data/**", "parser_packs/**", "fixtures/private_opt_in/**", "providers/captures/private/**", "logs/**"):
        assert expected in rules
