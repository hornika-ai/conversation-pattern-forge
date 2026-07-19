"""Fail-closed entry boundary for a future private top-10 validation run.

This command is validated only with an external copy of the pinned public
Parser V1.4 synthetic example.  It does not claim that private retrieval has
been validated.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import conversation_pattern_forge.adapters.parser_pack_v14 as parser_v14
from conversation_pattern_forge.adapters.parser_pack_v14_normalizer import (
    NORMALIZER_VERSION,
    ParserPackV14Normalizer,
)
from conversation_pattern_forge.atlas.candidates import derive_question_driven_candidates
from conversation_pattern_forge.atlas.index import build_lexical_index
from conversation_pattern_forge.atlas.question import (
    QUESTION_COMPILER_VERSION,
    QUESTION_SCORER_VERSION,
)
from conversation_pattern_forge.atlas.scoring import SCORER_VERSION
from conversation_pattern_forge.atlas.signals import SIGNAL_EXTRACTOR_VERSION
from conversation_pattern_forge.corpus.models import CorpusConversation, CorpusPack
from conversation_pattern_forge.discovery.evidence_resolver import (
    EvidenceResolutionError,
    resolve_evidence_ref,
)
from conversation_pattern_forge.privacy.run_pseudonymization import (
    PSEUDONYMIZER_VERSION,
    PrivateRunPseudonymizer,
    PseudonymizationError,
)
from conversation_pattern_forge.privacy.sharing_policy import safe_demo_mode_enabled
from conversation_pattern_forge.public_vertical_slice import (
    TIE_BREAKER,
    compile_request_and_spec,
)
from conversation_pattern_forge.serialization import canonical_hash, canonical_json, pretty_json


PRIVATE_VALIDATION_ENV = "CPF_PRIVATE_VALIDATION"
PRIVATE_VALIDATION_LANE = "private-validation"
BOUNDARY_VERSION = "private-validation-entry-boundary/1.0.0"
ARTIFACT_STORE_VERSION = "private-ranking-artifact-store/1.0.0"
MAX_TOP_K = 10
SOURCE_CLASS = "private-validation"
DERIVED_CANDIDATES = "derived/conversation_candidates.jsonl"
DERIVED_DRILL_DOWN = "derived/drill_down_states.jsonl"
DERIVED_SUMMARY = "derived/run_summary.json"
RESTRICTED_MAPPING = "secrets/identity-resolution.json"
RUN_MANIFEST = "state/run_manifest.json"
EXPECTED_RUN_FILES = frozenset(
    {DERIVED_CANDIDATES, DERIVED_DRILL_DOWN, DERIVED_SUMMARY, RESTRICTED_MAPPING, RUN_MANIFEST}
)
EXPECTED_RUN_DIRECTORIES = frozenset({"derived", "secrets", "state"})
_ATOMIC_TEMP_TOKEN = re.compile(r"[0-9a-f]{16}")


class PrivateValidationBoundaryError(RuntimeError):
    """A console-safe boundary failure that contains no sensitive values."""


@dataclass(frozen=True, slots=True)
class PrivateRunHygieneWarnings:
    """Safe aggregate counts for regular files outside the run contract."""

    ignored_regular_artifact_count: int
    macos_metadata_count: int
    hidden_regular_count: int
    undeclared_regular_count: int

    def __post_init__(self) -> None:
        counts = (
            self.macos_metadata_count,
            self.hidden_regular_count,
            self.undeclared_regular_count,
        )
        if any(
            isinstance(value, bool) or not isinstance(value, int) or value < 0
            for value in counts
        ):
            raise ValueError("private run hygiene counts must be non-negative integers")
        if self.ignored_regular_artifact_count != sum(counts):
            raise ValueError("ignored regular artifact count must equal category counts")

    def to_safe_dict(self) -> dict[str, int]:
        return {
            "ignored_regular_artifact_count": self.ignored_regular_artifact_count,
            "macos_metadata_count": self.macos_metadata_count,
            "hidden_regular_count": self.hidden_regular_count,
            "undeclared_regular_count": self.undeclared_regular_count,
        }


@dataclass(frozen=True, slots=True)
class PrivateRunVerificationResult:
    """Strict contractual verification plus metadata-only hygiene warnings."""

    manifest: dict[str, Any]
    mapping: dict[str, Any]
    candidates: tuple[dict[str, Any], ...]
    hygiene_warnings: PrivateRunHygieneWarnings


@dataclass(frozen=True, slots=True)
class PrivateValidationScanResult:
    output_directory: Path
    run_id: str
    pack_fingerprint: str
    question_hash: str
    candidate_ids: tuple[str, ...]
    candidate_scores: tuple[float, ...]
    artifact_hashes: dict[str, str]


def repository_root() -> Path:
    return Path(__file__).resolve().parents[2]


def require_private_validation_opt_in(
    *,
    lane: str | None,
    confirmed: bool,
    environment: Mapping[str, str] | None = None,
) -> None:
    """Require all three gates without touching any input or output path."""
    current = os.environ if environment is None else environment
    if current.get(PRIVATE_VALIDATION_ENV) != "1":
        raise PrivateValidationBoundaryError("private_validation_gate:environment_opt_in_required")
    if lane != PRIVATE_VALIDATION_LANE:
        raise PrivateValidationBoundaryError("private_validation_gate:lane_opt_in_required")
    if confirmed is not True:
        raise PrivateValidationBoundaryError("private_validation_gate:confirmation_required")


def _reject_symlink_chain(path: Path, *, code: str) -> None:
    for candidate in (path, *path.parents):
        if candidate.is_symlink():
            raise PrivateValidationBoundaryError(f"private_validation_path:{code}:symlink_refused")


def _is_within(path: Path, parent: Path) -> bool:
    return path == parent or path.is_relative_to(parent)


def _validate_external_existing_directory(
    path: Path,
    *,
    root: Path,
    code: str,
) -> Path:
    raw = Path(path)
    if not raw.is_absolute():
        raise PrivateValidationBoundaryError(f"private_validation_path:{code}:absolute_path_required")
    _reject_symlink_chain(raw, code=code)
    try:
        resolved = raw.resolve(strict=True)
        mode = resolved.stat().st_mode
    except OSError as error:
        raise PrivateValidationBoundaryError(
            f"private_validation_path:{code}:plain_directory_required"
        ) from error
    if not stat.S_ISDIR(mode):
        raise PrivateValidationBoundaryError(
            f"private_validation_path:{code}:plain_directory_required"
        )
    if _is_within(resolved, root.resolve()):
        raise PrivateValidationBoundaryError(f"private_validation_path:{code}:repository_path_refused")
    return resolved


def _validate_external_new_output(path: Path, *, root: Path) -> Path:
    raw = Path(path)
    if not raw.is_absolute():
        raise PrivateValidationBoundaryError(
            "private_validation_path:output:absolute_path_required"
        )
    _reject_symlink_chain(raw, code="output")
    resolved = raw.resolve(strict=False)
    if _is_within(resolved, root.resolve()):
        raise PrivateValidationBoundaryError(
            "private_validation_path:output:repository_path_refused"
        )
    if raw.exists() or raw.is_symlink():
        raise PrivateValidationBoundaryError(
            "private_validation_path:output:new_directory_required"
        )
    parent = raw.parent
    _reject_symlink_chain(parent, code="output")
    try:
        resolved_parent = parent.resolve(strict=True)
        mode = resolved_parent.stat().st_mode
    except OSError as error:
        raise PrivateValidationBoundaryError(
            "private_validation_path:output:plain_parent_required"
        ) from error
    if not stat.S_ISDIR(mode) or _is_within(resolved_parent, root.resolve()):
        raise PrivateValidationBoundaryError(
            "private_validation_path:output:plain_external_parent_required"
        )
    return resolved


def validate_scan_paths(input_directory: Path, output_directory: Path) -> tuple[Path, Path]:
    root = repository_root().resolve()
    source = _validate_external_existing_directory(input_directory, root=root, code="input")
    output = _validate_external_new_output(output_directory, root=root)
    if _is_within(source, output) or _is_within(output, source):
        raise PrivateValidationBoundaryError(
            "private_validation_path:input_output_relationship_refused"
        )
    return source, output


def validate_inspection_paths(input_directory: Path, run_directory: Path) -> tuple[Path, Path]:
    root = repository_root().resolve()
    source = _validate_external_existing_directory(input_directory, root=root, code="input")
    run = _validate_external_existing_directory(run_directory, root=root, code="run")
    if _is_within(source, run) or _is_within(run, source):
        raise PrivateValidationBoundaryError(
            "private_validation_path:input_run_relationship_refused"
        )
    return source, run


def _validate_top_k(top_k: int) -> None:
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= MAX_TOP_K:
        raise PrivateValidationBoundaryError("private_validation_scan:top_k_must_be_between_1_and_10")


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise PrivateValidationBoundaryError("private_validation_run:invalid_json") from error
    if not isinstance(value, dict):
        raise PrivateValidationBoundaryError("private_validation_run:object_required")
    return value


def _sha256_bytes(value: bytes) -> str:
    return f"sha256:{hashlib.sha256(value).hexdigest()}"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as error:
        raise PrivateValidationBoundaryError("private_validation_run:artifact_unreadable") from error
    return f"sha256:{digest.hexdigest()}"


def _atomic_write(path: Path, content: str) -> None:
    temporary = path.parent / f".{path.name}.tmp-{secrets.token_hex(8)}"
    descriptor: int | None = None
    try:
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            descriptor = None
            handle.write(content.encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    except OSError as error:
        if descriptor is not None:
            os.close(descriptor)
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise PrivateValidationBoundaryError("private_validation_store:atomic_write_failed") from error


def _write_private_run(output: Path, rendered: dict[str, str]) -> dict[str, str]:
    if set(rendered) != EXPECTED_RUN_FILES:
        raise PrivateValidationBoundaryError("private_validation_store:unexpected_artifact_set")
    try:
        output.mkdir(mode=0o700)
        for child in ("derived", "secrets", "state"):
            directory = output / child
            directory.mkdir(mode=0o700)
            os.chmod(directory, 0o700)
        os.chmod(output, 0o700)
        for relative in sorted(EXPECTED_RUN_FILES - {RUN_MANIFEST}):
            _atomic_write(output / relative, rendered[relative])
        _atomic_write(output / RUN_MANIFEST, rendered[RUN_MANIFEST])
    except (OSError, PrivateValidationBoundaryError) as error:
        try:
            if output.exists() and not output.is_symlink():
                shutil.rmtree(output)
        except OSError:
            pass
        if isinstance(error, PrivateValidationBoundaryError):
            raise
        raise PrivateValidationBoundaryError("private_validation_store:publication_failed") from error
    return {
        relative: _sha256_bytes(rendered[relative].encode("utf-8"))
        for relative in sorted(EXPECTED_RUN_FILES)
    }


def _conversation_for_candidate(
    candidate_conversation_id: str,
    pack: CorpusPack,
) -> CorpusConversation:
    matches = [item for item in pack.conversations if item.conversation_id == candidate_conversation_id]
    if len(matches) != 1 or matches[0].source_identity is None:
        raise PrivateValidationBoundaryError(
            "private_validation_identity:candidate_conversation_must_resolve_once"
        )
    return matches[0]


def _sanitize_reason(reason: str, replacements: dict[str, str]) -> str:
    sanitized = reason
    for source, pseudonymous in sorted(replacements.items(), key=lambda item: -len(item[0])):
        sanitized = sanitized.replace(source, pseudonymous)
    if sanitized.startswith("question_relevance|"):
        fields = sanitized.split("|")
        rewritten: list[str] = []
        for field in fields:
            if field.startswith("matched_terms="):
                value = field.split("=", 1)[1]
                count = 0 if value == "none" else len([item for item in value.split(",") if item])
                rewritten.append(f"matched_term_count={count}")
            else:
                rewritten.append(field)
        sanitized = "|".join(rewritten)
    return sanitized


def _replace_evidence_refs(value: Any, replacements: dict[str, str]) -> Any:
    if isinstance(value, str):
        return replacements.get(value, value)
    if isinstance(value, list):
        return [_replace_evidence_refs(item, replacements) for item in value]
    if isinstance(value, dict):
        return {
            key: _replace_evidence_refs(item, replacements)
            for key, item in value.items()
        }
    return value


def _build_private_artifacts(
    *,
    pack: CorpusPack,
    candidates: tuple[Any, ...],
    question: str,
    lexical_index_hash: str,
    top_k: int,
    secret: bytes,
) -> tuple[dict[str, str], tuple[str, ...], tuple[float, ...], str, str]:
    pseudonymizer = PrivateRunPseudonymizer(secret)
    question_hash = pseudonymizer.question_hash(question)
    mapping_conversations: list[dict[str, Any]] = []
    mapping_candidates: list[dict[str, str]] = []
    derived_candidates: list[dict[str, Any]] = []

    for candidate in candidates:
        corpus_conversation_id = candidate.corpus_conversation_id
        if corpus_conversation_id is None:
            raise PrivateValidationBoundaryError(
                "private_validation_identity:explicit_corpus_identity_required"
            )
        conversation = _conversation_for_candidate(corpus_conversation_id, pack)
        source_conversation_id = conversation.source_identity.conversation_id
        pseudonymous_conversation_id = pseudonymizer.conversation(source_conversation_id)
        pseudonymous_candidate_id = pseudonymizer.candidate(
            source_conversation_id, candidate.candidate_hash
        )
        evidence_replacements: dict[str, str] = {}
        message_rows: list[dict[str, Any]] = []
        for message in conversation.messages:
            if message.source_identity is None or message.source_identity.node_id is None:
                raise PrivateValidationBoundaryError(
                    "private_validation_identity:message_source_identity_required"
                )
            pseudonymous_message_id = pseudonymizer.message(
                source_conversation_id,
                source_message_id=message.source_identity.message_id,
                source_node_id=message.source_identity.node_id,
            )
            pseudonymous_ref = (
                f"evidence://{pseudonymous_conversation_id}/{pseudonymous_message_id}"
            )
            evidence_replacements[message.evidence_ref] = pseudonymous_ref
            message_rows.append(
                {
                    "source_message_id": message.source_identity.message_id,
                    "source_node_id": message.source_identity.node_id,
                    "corpus_message_id": message.message_id,
                    "pseudonymous_message_id": pseudonymous_message_id,
                    "pseudonymous_evidence_ref": pseudonymous_ref,
                }
            )

        signals = _replace_evidence_refs(candidate.signals.to_dict(), evidence_replacements)
        evidence_refs = [
            evidence_replacements[ref]
            for ref in candidate.evidence_refs
            if ref in evidence_replacements
        ]
        if len(evidence_refs) != len(candidate.evidence_refs):
            raise PrivateValidationBoundaryError(
                "private_validation_identity:evidence_mapping_incomplete"
            )
        reasons = [
            _sanitize_reason(reason, evidence_replacements) for reason in candidate.reasons
        ]
        base = {
            "candidate_id": pseudonymous_candidate_id,
            "pseudonymous_conversation_id": pseudonymous_conversation_id,
            "identity_kind": "run_scoped_hmac_sha256_pseudonym",
            "score": candidate.score,
            "signals": signals,
            "reasons": reasons,
            "evidence_refs": evidence_refs,
            "context_status": candidate.context_status,
        }
        derived_candidates.append({**base, "candidate_hash": canonical_hash(base)})
        mapping_candidates.append(
            {
                "corpus_candidate_id": candidate.candidate_id,
                "corpus_conversation_id": corpus_conversation_id,
                "pseudonymous_candidate_id": pseudonymous_candidate_id,
                "pseudonymous_conversation_id": pseudonymous_conversation_id,
                "source_conversation_id": source_conversation_id,
            }
        )
        mapping_conversations.append(
            {
                "source_conversation_id": source_conversation_id,
                "corpus_conversation_id": corpus_conversation_id,
                "pseudonymous_conversation_id": pseudonymous_conversation_id,
                "messages": message_rows,
            }
        )

    candidate_ids = tuple(item["candidate_id"] for item in derived_candidates)
    candidate_scores = tuple(item["score"] for item in derived_candidates)
    candidates_content = "".join(canonical_json(item) + "\n" for item in derived_candidates)
    drill_down_base = {
        "ordered_candidate_ids": list(candidate_ids),
        "inspected_candidate_ids": [],
        "selected_candidate_id": None,
        "tie_breaker": TIE_BREAKER,
        "status": "inspection_required",
        "human_inspection_confirmed": False,
    }
    drill_down = {
        "drill_down_id": (
            "private-drill-down-"
            + canonical_hash(drill_down_base).removeprefix("sha256:")[:16]
        ),
        **drill_down_base,
    }
    drill_content = canonical_json(drill_down) + "\n"
    candidate_artifact_hash = _sha256_bytes(candidates_content.encode("utf-8"))
    drill_artifact_hash = _sha256_bytes(drill_content.encode("utf-8"))
    run_seed = {
        "boundary_version": BOUNDARY_VERSION,
        "pack_fingerprint": pack.source_hash,
        "question_hash": question_hash,
        "top_k": top_k,
        "candidate_artifact_hash": candidate_artifact_hash,
        "drill_down_artifact_hash": drill_artifact_hash,
    }
    run_id = f"private-ranking-run-{canonical_hash(run_seed).removeprefix('sha256:')[:16]}"
    summary = {
        "schema_version": ARTIFACT_STORE_VERSION,
        "run_id": run_id,
        "lane": PRIVATE_VALIDATION_LANE,
        "boundary_validation_basis": "external_copy_of_public_contract_fixture",
        "versions": {
            "boundary": BOUNDARY_VERSION,
            "reader": parser_v14.ADAPTER_VERSION,
            "normalizer": NORMALIZER_VERSION,
            "pseudonymizer": PSEUDONYMIZER_VERSION,
            "question_compiler": QUESTION_COMPILER_VERSION,
            "question_scorer": QUESTION_SCORER_VERSION,
            "signal_extractor": SIGNAL_EXTRACTOR_VERSION,
            "candidate_scorer": SCORER_VERSION,
        },
        "pack_fingerprint": pack.source_hash,
        "question_hash": question_hash,
        "top_k": top_k,
        "candidate_count": len(derived_candidates),
        "lexical_index_hash": lexical_index_hash,
        "artifact_hashes": {
            DERIVED_CANDIDATES: candidate_artifact_hash,
            DERIVED_DRILL_DOWN: drill_artifact_hash,
        },
        "drill_down_status": "inspection_required",
        "inspected_candidate_ids": [],
        "selected_candidate_id": None,
        "human_inspection_confirmed": False,
        "provider_call_performed": False,
    }
    summary_content = pretty_json(summary)
    mapping = {
        "schema_version": "private-identity-resolution/1.0.0",
        "run_id": run_id,
        "pseudonymizer_version": PSEUDONYMIZER_VERSION,
        "reversibility": "pseudonymization_reversible_via_external_mapping",
        "run_secret_hex": secret.hex(),
        "pack_fingerprint": pack.source_hash,
        "candidates": mapping_candidates,
        "conversations": mapping_conversations,
    }
    mapping_content = pretty_json(mapping)
    published_hashes = {
        DERIVED_CANDIDATES: candidate_artifact_hash,
        DERIVED_DRILL_DOWN: drill_artifact_hash,
        DERIVED_SUMMARY: _sha256_bytes(summary_content.encode("utf-8")),
        RESTRICTED_MAPPING: _sha256_bytes(mapping_content.encode("utf-8")),
    }
    manifest_base = {
        "schema_version": ARTIFACT_STORE_VERSION,
        "run_id": run_id,
        "status": "complete",
        "pack_fingerprint": pack.source_hash,
        "question_hash": question_hash,
        "top_k": top_k,
        "artifact_hashes": published_hashes,
        "human_inspection_confirmed": False,
        "provider_call_performed": False,
    }
    manifest_tag = hmac.new(
        secret,
        canonical_json(manifest_base).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    manifest_content = pretty_json(
        {**manifest_base, "integrity_tag": f"hmac-sha256:{manifest_tag}"}
    )
    return (
        {
            DERIVED_CANDIDATES: candidates_content,
            DERIVED_DRILL_DOWN: drill_content,
            DERIVED_SUMMARY: summary_content,
            RESTRICTED_MAPPING: mapping_content,
            RUN_MANIFEST: manifest_content,
        },
        candidate_ids,
        candidate_scores,
        run_id,
        question_hash,
    )


def _rank_external_pack(
    input_directory: Path,
    question: str,
    *,
    top_k: int,
) -> tuple[CorpusPack, tuple[Any, ...], str]:
    if not safe_demo_mode_enabled():
        raise PrivateValidationBoundaryError("private_validation_scan:safe_demo_mode_required")
    try:
        raw = parser_v14.read_parser_pack_v14(input_directory)
        pack = ParserPackV14Normalizer().normalize(raw, source_class=SOURCE_CLASS)
        root = repository_root()
        taxonomy = _load_json(root / "configs/atlas_taxonomy.v1.json")
        weights = _load_json(root / "configs/scan_weights.v1.json")
        _, spec = compile_request_and_spec(
            question,
            pack,
            taxonomy=taxonomy,
            weights_config=weights,
        )
        lexical_index = build_lexical_index(pack.conversations)
        candidates = derive_question_driven_candidates(
            pack.conversations,
            weights["weights"],
            question_terms=tuple(spec.query_constraints["question_terms"]),
            scan_spec_hash=spec.spec_hash,
        )
    except (OSError, ValueError, parser_v14.ParserPackV14Error) as error:
        raise PrivateValidationBoundaryError("private_validation_scan:input_validation_failed") from error
    return pack, candidates[:top_k], lexical_index.index_hash


def scan_private_validation(
    *,
    input_directory: Path,
    output_directory: Path,
    question: str,
    top_k: int = MAX_TOP_K,
    lane: str | None,
    confirmed: bool,
    environment: Mapping[str, str] | None = None,
    run_secret: bytes | None = None,
) -> PrivateValidationScanResult:
    """Run the boundary; tests may inject a synthetic secret, production may not."""
    require_private_validation_opt_in(
        lane=lane,
        confirmed=confirmed,
        environment=environment,
    )
    _validate_top_k(top_k)
    if not isinstance(question, str) or not question.strip():
        raise PrivateValidationBoundaryError("private_validation_scan:non_empty_question_required")
    source, output = validate_scan_paths(input_directory, output_directory)
    pack, candidates, lexical_index_hash = _rank_external_pack(source, question, top_k=top_k)
    secret = secrets.token_bytes(32) if run_secret is None else run_secret
    try:
        rendered, candidate_ids, candidate_scores, run_id, question_hash = (
            _build_private_artifacts(
                pack=pack,
                candidates=candidates,
                question=question,
                lexical_index_hash=lexical_index_hash,
                top_k=top_k,
                secret=secret,
            )
        )
    except (PseudonymizationError, ValueError) as error:
        raise PrivateValidationBoundaryError(
            "private_validation_scan:pseudonymization_failed"
        ) from error
    hashes = _write_private_run(output, rendered)
    return PrivateValidationScanResult(
        output_directory=output,
        run_id=run_id,
        pack_fingerprint=pack.source_hash,
        question_hash=question_hash,
        candidate_ids=candidate_ids,
        candidate_scores=candidate_scores,
        artifact_hashes=hashes,
    )


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
        values = [json.loads(line) for line in lines]
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise PrivateValidationBoundaryError("private_validation_run:invalid_jsonl") from error
    if any(not isinstance(value, dict) for value in values):
        raise PrivateValidationBoundaryError("private_validation_run:object_records_required")
    return values


def _is_atomic_publication_residue(relative: Path) -> bool:
    for contractual_relative in EXPECTED_RUN_FILES:
        contractual = Path(contractual_relative)
        prefix = f".{contractual.name}.tmp-"
        if relative.parent != contractual.parent or not relative.name.startswith(prefix):
            continue
        return _ATOMIC_TEMP_TOKEN.fullmatch(relative.name.removeprefix(prefix)) is not None
    return False


def _inventory_private_run_metadata(run: Path) -> PrivateRunHygieneWarnings:
    """Inspect entry metadata without opening undeclared regular files."""
    try:
        root_mode = os.lstat(run).st_mode
        if stat.S_ISLNK(root_mode) or not stat.S_ISDIR(root_mode):
            raise PrivateValidationBoundaryError("private_validation_run:plain_root_required")
        if root_mode & 0o077:
            raise PrivateValidationBoundaryError("private_validation_run:permissions_too_open")

        found_directories: set[str] = set()
        pending = [run]
        macos_metadata_count = 0
        hidden_regular_count = 0
        undeclared_regular_count = 0
        while pending:
            directory = pending.pop()
            with os.scandir(directory) as entries:
                for entry in entries:
                    path = Path(entry.path)
                    relative = path.relative_to(run)
                    relative_name = relative.as_posix()
                    mode = os.lstat(path).st_mode
                    if relative_name in EXPECTED_RUN_FILES:
                        if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
                            raise PrivateValidationBoundaryError(
                                "private_validation_run:required_artifact_not_regular"
                            )
                        if mode & 0o077:
                            raise PrivateValidationBoundaryError(
                                "private_validation_run:permissions_too_open"
                            )
                        continue
                    if stat.S_ISLNK(mode):
                        raise PrivateValidationBoundaryError(
                            "private_validation_run:unexpected_symlink"
                        )
                    if stat.S_ISDIR(mode):
                        if relative_name not in EXPECTED_RUN_DIRECTORIES:
                            raise PrivateValidationBoundaryError(
                                "private_validation_run:unexpected_directory"
                            )
                        if mode & 0o077:
                            raise PrivateValidationBoundaryError(
                                "private_validation_run:permissions_too_open"
                            )
                        found_directories.add(relative_name)
                        pending.append(path)
                        continue
                    if not stat.S_ISREG(mode):
                        raise PrivateValidationBoundaryError(
                            "private_validation_run:unexpected_special_file"
                        )
                    if _is_atomic_publication_residue(relative):
                        raise PrivateValidationBoundaryError(
                            "private_validation_run:incomplete_publication_artifact"
                        )
                    if path.name == ".DS_Store":
                        macos_metadata_count += 1
                    elif path.name.startswith("."):
                        hidden_regular_count += 1
                    else:
                        undeclared_regular_count += 1

        if found_directories != EXPECTED_RUN_DIRECTORIES:
            raise PrivateValidationBoundaryError(
                "private_validation_run:required_directory_missing"
            )
        for relative in EXPECTED_RUN_FILES:
            artifact = run / relative
            try:
                mode = os.lstat(artifact).st_mode
            except FileNotFoundError as error:
                raise PrivateValidationBoundaryError(
                    "private_validation_run:required_artifact_missing"
                ) from error
            if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
                raise PrivateValidationBoundaryError(
                    "private_validation_run:required_artifact_not_regular"
                )
            if mode & 0o077:
                raise PrivateValidationBoundaryError(
                    "private_validation_run:permissions_too_open"
                )
    except PrivateValidationBoundaryError:
        raise
    except OSError as error:
        raise PrivateValidationBoundaryError(
            "private_validation_run:artifact_set_unreadable"
        ) from error

    ignored_regular_artifact_count = (
        macos_metadata_count + hidden_regular_count + undeclared_regular_count
    )
    return PrivateRunHygieneWarnings(
        ignored_regular_artifact_count=ignored_regular_artifact_count,
        macos_metadata_count=macos_metadata_count,
        hidden_regular_count=hidden_regular_count,
        undeclared_regular_count=undeclared_regular_count,
    )


def _verify_private_run(run: Path) -> PrivateRunVerificationResult:
    hygiene_warnings = _inventory_private_run_metadata(run)
    try:
        manifest = _load_json(run / RUN_MANIFEST)
        mapping = _load_json(run / RESTRICTED_MAPPING)
    except PrivateValidationBoundaryError:
        raise
    if manifest.get("status") != "complete":
        raise PrivateValidationBoundaryError("private_validation_run:not_complete")
    hashes = manifest.get("artifact_hashes")
    if not isinstance(hashes, dict) or set(hashes) != EXPECTED_RUN_FILES - {RUN_MANIFEST}:
        raise PrivateValidationBoundaryError("private_validation_run:hash_manifest_invalid")
    for relative, expected in hashes.items():
        if not isinstance(expected, str) or _sha256_file(run / relative) != expected:
            raise PrivateValidationBoundaryError("private_validation_run:artifact_hash_mismatch")
    try:
        secret = bytes.fromhex(mapping["run_secret_hex"])
    except (KeyError, TypeError, ValueError) as error:
        raise PrivateValidationBoundaryError("private_validation_run:restricted_mapping_invalid") from error
    manifest_base = {key: value for key, value in manifest.items() if key != "integrity_tag"}
    expected_tag = "hmac-sha256:" + hmac.new(
        secret,
        canonical_json(manifest_base).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(str(manifest.get("integrity_tag", "")), expected_tag):
        raise PrivateValidationBoundaryError("private_validation_run:integrity_tag_mismatch")
    candidates = tuple(_load_jsonl(run / DERIVED_CANDIDATES))
    return PrivateRunVerificationResult(
        manifest=manifest,
        mapping=mapping,
        candidates=candidates,
        hygiene_warnings=hygiene_warnings,
    )


def inspect_private_validation_candidate(
    *,
    input_directory: Path,
    run_directory: Path,
    candidate_id: str,
    lane: str | None,
    confirmed: bool,
    environment: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Resolve only one selected candidate without recording inspection state."""
    require_private_validation_opt_in(
        lane=lane,
        confirmed=confirmed,
        environment=environment,
    )
    if not candidate_id:
        raise PrivateValidationBoundaryError("private_validation_inspect:candidate_id_required")
    source, run = validate_inspection_paths(input_directory, run_directory)
    verification = _verify_private_run(run)
    manifest = verification.manifest
    mapping = verification.mapping
    candidates = verification.candidates
    selected = [item for item in candidates if item.get("candidate_id") == candidate_id]
    if len(selected) != 1:
        raise PrivateValidationBoundaryError(
            "private_validation_inspect:candidate_must_resolve_once"
        )
    try:
        raw = parser_v14.read_parser_pack_v14(source)
        if raw.source_hash != manifest.get("pack_fingerprint"):
            raise PrivateValidationBoundaryError(
                "private_validation_inspect:pack_fingerprint_mismatch"
            )
        pack = ParserPackV14Normalizer().normalize(raw, source_class=SOURCE_CLASS)
        secret = bytes.fromhex(mapping["run_secret_hex"])
        pseudonymizer = PrivateRunPseudonymizer(secret)
    except PrivateValidationBoundaryError:
        raise
    except (OSError, ValueError, KeyError, parser_v14.ParserPackV14Error) as error:
        raise PrivateValidationBoundaryError(
            "private_validation_inspect:input_or_mapping_invalid"
        ) from error

    mapping_candidates = mapping.get("candidates")
    mapping_conversations = mapping.get("conversations")
    if (
        not isinstance(mapping_candidates, list)
        or any(not isinstance(item, dict) for item in mapping_candidates)
        or not isinstance(mapping_conversations, list)
        or any(not isinstance(item, dict) for item in mapping_conversations)
    ):
        raise PrivateValidationBoundaryError(
            "private_validation_inspect:restricted_mapping_invalid"
        )
    candidate_rows = [
        item for item in mapping_candidates
        if item.get("pseudonymous_candidate_id") == candidate_id
    ]
    if len(candidate_rows) != 1:
        raise PrivateValidationBoundaryError(
            "private_validation_inspect:candidate_mapping_must_resolve_once"
        )
    candidate_mapping = candidate_rows[0]
    conversation_rows = [
        item for item in mapping_conversations
        if item.get("pseudonymous_conversation_id")
        == selected[0].get("pseudonymous_conversation_id")
    ]
    if len(conversation_rows) != 1:
        raise PrivateValidationBoundaryError(
            "private_validation_inspect:conversation_mapping_must_resolve_once"
        )
    conversation_mapping = conversation_rows[0]
    source_conversation_id = conversation_mapping.get("source_conversation_id")
    if (
        not isinstance(source_conversation_id, str)
        or pseudonymizer.conversation(source_conversation_id)
        != conversation_mapping.get("pseudonymous_conversation_id")
        or candidate_mapping.get("source_conversation_id") != source_conversation_id
    ):
        raise PrivateValidationBoundaryError(
            "private_validation_inspect:conversation_mapping_incoherent"
        )

    normalized_conversations = [
        item
        for item in pack.conversations
        if item.source_identity is not None
        and item.source_identity.conversation_id == source_conversation_id
    ]
    if len(normalized_conversations) != 1:
        raise PrivateValidationBoundaryError(
            "private_validation_inspect:source_conversation_must_resolve_once"
        )
    normalized = normalized_conversations[0]
    mapping_messages = conversation_mapping.get("messages")
    if not isinstance(mapping_messages, list) or any(
        not isinstance(item, dict) for item in mapping_messages
    ):
        raise PrivateValidationBoundaryError(
            "private_validation_inspect:message_mapping_invalid"
        )
    resolved_messages: list[dict[str, Any]] = []
    evidence_refs = selected[0].get("evidence_refs")
    if not isinstance(evidence_refs, list) or not evidence_refs:
        raise PrivateValidationBoundaryError(
            "private_validation_inspect:evidence_refs_required"
        )
    for pseudonymous_ref in evidence_refs:
        matching_rows = [
            item
            for item in mapping_messages
            if item.get("pseudonymous_evidence_ref") == pseudonymous_ref
        ]
        if len(matching_rows) != 1:
            raise PrivateValidationBoundaryError(
                "private_validation_inspect:evidence_mapping_must_resolve_once"
            )
        row = matching_rows[0]
        source_message_id = row.get("source_message_id")
        source_node_id = row.get("source_node_id")
        if source_message_id is not None and not isinstance(source_message_id, str):
            raise PrivateValidationBoundaryError(
                "private_validation_inspect:message_mapping_incoherent"
            )
        if not isinstance(source_node_id, str) or (
            pseudonymizer.message(
                source_conversation_id,
                source_message_id=source_message_id,
                source_node_id=source_node_id,
            )
            != row.get("pseudonymous_message_id")
        ):
            raise PrivateValidationBoundaryError(
                "private_validation_inspect:message_mapping_incoherent"
            )
        corpus_ref = (
            f"evidence://{conversation_mapping.get('corpus_conversation_id')}/"
            f"{row.get('corpus_message_id')}"
        )
        try:
            message = resolve_evidence_ref(pack, corpus_ref)
        except EvidenceResolutionError as error:
            raise PrivateValidationBoundaryError(
                "private_validation_inspect:corpus_evidence_must_resolve_once"
            ) from error
        if message not in normalized.messages:
            raise PrivateValidationBoundaryError(
                "private_validation_inspect:evidence_outside_candidate"
            )
        resolved_messages.append(
            {
                "evidence_ref": pseudonymous_ref,
                "role": message.role,
                "content_type": message.content_type,
                "text": message.content,
            }
        )
    return {
        "operation": "inspect_one_candidate",
        "candidate_id": candidate_id,
        "message_count": len(resolved_messages),
        "messages": resolved_messages,
        "inspection_scope": "selected_candidate_evidence_only",
        "human_inspection_confirmed": False,
        "inspected_candidate_ids_mutated": False,
        "provider_call_performed": False,
        **verification.hygiene_warnings.to_safe_dict(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    scan = subparsers.add_parser("scan")
    scan.add_argument("--lane", required=True)
    scan.add_argument("--confirm-private-validation", action="store_true")
    scan.add_argument("--input", type=Path, required=True)
    scan.add_argument("--output", type=Path, required=True)
    scan.add_argument("--question", required=True)
    scan.add_argument("--top-k", type=int, default=MAX_TOP_K)
    inspect = subparsers.add_parser("inspect")
    inspect.add_argument("--lane", required=True)
    inspect.add_argument("--confirm-private-validation", action="store_true")
    inspect.add_argument("--input", type=Path, required=True)
    inspect.add_argument("--run-dir", type=Path, required=True)
    inspect.add_argument("--candidate-id", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "scan":
            result = scan_private_validation(
                input_directory=args.input,
                output_directory=args.output,
                question=args.question,
                top_k=args.top_k,
                lane=args.lane,
                confirmed=args.confirm_private_validation,
            )
            report = {
                "operation": "scan",
                "status": "complete",
                "run_id": result.run_id,
                "candidate_count": len(result.candidate_ids),
                "top_k": args.top_k,
                "provider_call_performed": False,
            }
        else:
            report = inspect_private_validation_candidate(
                input_directory=args.input,
                run_directory=args.run_dir,
                candidate_id=args.candidate_id,
                lane=args.lane,
                confirmed=args.confirm_private_validation,
            )
    except (PrivateValidationBoundaryError, PseudonymizationError) as error:
        parser.error(str(error))
    print(canonical_json(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
