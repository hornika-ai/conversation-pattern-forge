#!/usr/bin/env python3
"""Fail closed on likely private data, secrets, unsafe captures, and symlinks.

The scanner uses only the Python standard library. By default it checks every
tracked, staged, or unignored file in the repository. It reports paths and rule
names only; it never prints matched payloads.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path


FORBIDDEN_EXPORT_NAMES = {
    "conversations.json",
    "conversations.jsonl",
    "messages.json",
    "messages.jsonl",
    "user.json",
    "shared_conversations.json",
}
FORBIDDEN_MAPPING_NAME_FRAGMENTS = {"pseudonym_map", "redaction_map", "identity_map", "approval_private"}
TEXT_SUFFIXES = {".md", ".txt", ".json", ".jsonl", ".toml", ".ini", ".yaml", ".yml", ".py", ".env", ".example"}
DATA_SUFFIXES = {".json", ".jsonl", ".csv", ".tsv", ".parquet"}
PUBLIC_DATA_PREFIXES = (
    Path("fixtures/public"),
    Path("fixtures/synthetic"),
    Path("fixtures/approved_public"),
    Path("tests/fixtures/synthetic"),
)
MAX_DATA_BYTES = 1_000_000
TRUSTED_PARSER_CONTRACT_PREFIX = Path(
    "contracts/upstream/parser/openai-obsidian-pack-v1.4"
)
TRUSTED_PARSER_CONTRACT_PROVENANCE = Path(
    "contracts/upstream/parser/openai-obsidian-pack-v1.4.provenance.json"
)
TRUSTED_PARSER_CONTRACT_MANIFEST_SHA256 = (
    "94e535b7a6255e531a2cde34bb42eb7c544efa6d0a4e404bbd815525016192bc"
)
TRUSTED_PARSER_EXPORT_RECORDS = frozenset(
    {
        TRUSTED_PARSER_CONTRACT_PREFIX
        / "synthetic-example/pack/90_Evidence/conversations.jsonl",
        TRUSTED_PARSER_CONTRACT_PREFIX
        / "synthetic-example/pack/90_Evidence/messages.jsonl",
    }
)

SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"(?i)(?:api[_-]?key|secret|token)\s*[:=]\s*[\"']?[A-Za-z0-9_-]{20,}"),
)
ABSOLUTE_PERSONAL_PATH_PATTERNS = (
    re.compile(r"/Users/[^/\s]+/"),
    re.compile(r"/home/[^/\s]+/"),
    re.compile(r"[A-Za-z]:\\\\Users\\\\[^\\\s]+\\\\"),
)
PRIVATE_FIELD_PATTERN = re.compile(r'"(?:parser_conversation_id|source_archive_path|private_mapping|real_conversation_id)"\s*:\s*"[^\"]+"')
EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_PATTERN = re.compile(r"(?<![\d-])(?:\+\d{8,15}|\(\d{2,4}\)[\d .-]{6,}|\d{3}[ .]\d{3}[ .]\d{4})(?!\d)")


def _repository_files(root: Path) -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode == 0:
        return sorted(root / line for line in result.stdout.splitlines() if line)
    return sorted(path for path in root.rglob("*") if path.is_file() and ".git" not in path.parts)


def _is_public_dataset_file(relative: Path) -> bool:
    return relative.suffix.lower() in DATA_SUFFIXES and any(relative.is_relative_to(prefix) for prefix in PUBLIC_DATA_PREFIXES)


def _read_text(path: Path) -> str | None:
    if path.suffix.lower() not in TEXT_SUFFIXES and path.name not in {".gitignore", ".env.example"}:
        return None
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None


@functools.lru_cache(maxsize=4)
def _trusted_parser_contract_is_valid(root: Path) -> bool:
    contract_root = root / TRUSTED_PARSER_CONTRACT_PREFIX
    manifest_path = contract_root / "contract-manifest.json"
    provenance_path = root / TRUSTED_PARSER_CONTRACT_PROVENANCE
    try:
        provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
        manifest_bytes = manifest_path.read_bytes()
        manifest = json.loads(manifest_bytes)
    except (OSError, json.JSONDecodeError):
        return False
    if hashlib.sha256(manifest_bytes).hexdigest() != TRUSTED_PARSER_CONTRACT_MANIFEST_SHA256:
        return False
    if provenance.get("contract_manifest_sha256") != TRUSTED_PARSER_CONTRACT_MANIFEST_SHA256:
        return False
    if provenance.get("contract_bundle_version") != "1.0.2":
        return False
    if provenance.get("generated_from_source") is not True:
        return False
    if provenance.get("producer_reproducibility") != "clean-commit-verified":
        return False
    if provenance.get("provenance_status") != "public-committed-upstream-contract":
        return False
    if provenance.get("upstream_commit") != "21605d162220d4658b23de30077d52cd79237ffb":
        return False
    declared_hashes = manifest.get("file_hashes", {})
    actual_files = {
        path.relative_to(contract_root).as_posix()
        for path in contract_root.rglob("*")
        if path.is_file()
    }
    if actual_files != set(declared_hashes) | {"contract-manifest.json"}:
        return False
    for relative_name, expected in declared_hashes.items():
        path = contract_root / relative_name
        if path.is_symlink() or not path.is_file():
            return False
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            return False
    return True


def _validate_dataset_manifest(root: Path, data_path: Path, errors: list[str]) -> None:
    manifest_path = data_path.parent / "manifest.json"
    relative = data_path.relative_to(root)
    if not manifest_path.exists():
        errors.append(f"missing public dataset manifest: {relative}")
        return
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        errors.append(f"invalid public dataset manifest: {manifest_path.relative_to(root)}")
        return
    required = {"dataset_id", "source_class", "redaction_version", "approval_status", "approved_at", "content_hashes", "restrictions_of_use"}
    if not required.issubset(manifest):
        errors.append(f"incomplete public dataset manifest: {manifest_path.relative_to(root)}")
        return
    source_class = manifest.get("source_class")
    if source_class not in {"synthetic", "explicitly_approved"}:
        errors.append(f"invalid public source_class: {manifest_path.relative_to(root)}")
    declared = manifest.get("content_hashes", {}).get(data_path.name)
    actual = "sha256:" + hashlib.sha256(data_path.read_bytes()).hexdigest()
    if declared != actual:
        errors.append(f"post-redaction hash mismatch: {relative}")


def scan_repository(root: Path) -> list[str]:
    root = root.resolve()
    errors: list[str] = []
    repository_files = _repository_files(root)

    for path in repository_files:
        if path.is_symlink():
            errors.append(f"symlink forbidden: {path.relative_to(root)}")

    for path in repository_files:
        if not path.exists() or path.is_symlink() or not path.is_file():
            continue
        relative = path.relative_to(root)
        lower_name = path.name.lower()

        trusted_contract = relative.is_relative_to(TRUSTED_PARSER_CONTRACT_PREFIX) and _trusted_parser_contract_is_valid(root)
        if lower_name in FORBIDDEN_EXPORT_NAMES and not (
            relative in TRUSTED_PARSER_EXPORT_RECORDS and trusted_contract
        ):
            errors.append(f"known private export filename: {relative}")
        if any(fragment in lower_name for fragment in FORBIDDEN_MAPPING_NAME_FRAGMENTS):
            errors.append(f"private mapping filename: {relative}")

        if path.stat().st_size > MAX_DATA_BYTES and path.suffix.lower() in DATA_SUFFIXES:
            manifest_path = path.parent / "manifest.json"
            if not manifest_path.exists():
                errors.append(f"large data file without manifest: {relative}")

        text = _read_text(path)
        is_scanner_source = relative == Path("scripts/check_no_private_data.py")
        if text is not None and not is_scanner_source:
            if any(pattern.search(text) for pattern in SECRET_PATTERNS):
                errors.append(f"possible secret: {relative}")
            if any(pattern.search(text) for pattern in ABSOLUTE_PERSONAL_PATH_PATTERNS):
                errors.append(f"absolute personal path: {relative}")
            if PRIVATE_FIELD_PATTERN.search(text) and not trusted_contract:
                errors.append(f"possible private Parser identifier: {relative}")

        if _is_public_dataset_file(relative) and path.name != "manifest.json":
            _validate_dataset_manifest(root, path, errors)
            if text is not None and (EMAIL_PATTERN.search(text) or PHONE_PATTERN.search(text)):
                errors.append(f"possible personal identifier in public fixture: {relative}")

        if "provider_capture" in lower_name and path.suffix.lower() == ".json":
            try:
                capture = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                errors.append(f"invalid provider capture JSON: {relative}")
            else:
                kind = capture.get("capture_kind")
                approval = capture.get("approval_status")
                if kind == "captured_openai_replay" and approval != "approved_replay":
                    errors.append(f"unapproved captured replay: {relative}")
                if kind == "synthetic_fixture" and approval != "synthetic":
                    errors.append(f"mislabelled synthetic provider fixture: {relative}")

    return sorted(set(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    errors = scan_repository(args.root)
    if errors:
        print("Private-data safety check failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    checked = len(_repository_files(args.root.resolve()))
    print(f"Private-data safety check passed: {checked} repository file(s) inspected.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
