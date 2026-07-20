"""Derive proposed workflows from one verified public reviewed-Core run.

The bridge consumes the already-published ComparableOccurrences.  It never
recompiles the question, rebuilds the Atlas index, rescans, re-extracts
Episodes, or writes Obsidian notes.
"""

from __future__ import annotations

import argparse
import ctypes
import errno
import hashlib
import json
import os
import shutil
import stat
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from conversation_pattern_forge.core.assessment import (
    ASSESSOR_VERSION,
    VersionedPatternAssessment,
    assess_pattern,
)
from conversation_pattern_forge.core.occurrences import ComparableOccurrence
from conversation_pattern_forge.core.patterns import (
    DETECTOR_VERSION,
    PatternDetectionResult,
    RecurringPattern,
    detect_recurring_patterns,
)
from conversation_pattern_forge.core.workflow import (
    DERIVATION_VERSION,
    WorkflowCandidate,
    WorkflowDerivationResult,
    derive_workflow_candidate,
)
from conversation_pattern_forge.corpus_discovery_pipeline import validate_cli_paths
from conversation_pattern_forge.discovery.discovery_request import DiscoveryRequest
from conversation_pattern_forge.discovery.scan_run import ScanRun
from conversation_pattern_forge.discovery.scan_spec import ScanSpec
from conversation_pattern_forge.privacy.sharing_policy import safe_demo_mode_enabled
from conversation_pattern_forge.public_reviewed_core_slice import (
    RUN_FILENAME,
    CompletedReviewedCoreRun,
    PublicReviewedCoreSliceError,
    load_completed_reviewed_core_run,
)
from conversation_pattern_forge.review.note_locator import (
    validate_relative_markdown_path,
)
from conversation_pattern_forge.serialization import (
    canonical_hash,
    canonical_json,
    pretty_json,
)


BRIDGE_VERSION = "reviewed-pattern-workflow/1.0.0"
PROPOSAL_VERSION = "reviewed-workflow-proposal/1.0.0"
OBSIDIAN_NOTE_CONTRACT = "cpf-obsidian-note-v1"
PUBLIC_LANE = "public-fixture"
SOURCE_CLASS = "public-fixture"
DATA_LANE = "public"
OUTPUT_FILES = (
    "pattern_detection_summary.json",
    "recurring_patterns.jsonl",
    "pattern_assessments.jsonl",
    "workflow_candidates.jsonl",
    "reviewed_workflow_proposals.jsonl",
    "obsidian_note_descriptors.jsonl",
    "lineage_manifest.json",
)

RELATION_ORDER = {
    "source_question": 0,
    "derived_pattern": 1,
    "source_pattern": 2,
    "derived_workflow": 3,
    "parser_conversation_note": 4,
}
EDITABLE_FIELDS = (
    "human_review_status",
    "reviewed_at",
    "review_labels",
    "sections.human_review_notes",
)


class ReviewedPatternWorkflowError(ValueError):
    """Console-safe bridge failure."""


def _fail(code: str) -> ReviewedPatternWorkflowError:
    return ReviewedPatternWorkflowError(f"reviewed_pattern_workflow:{code}")


def _is_hash(value: object) -> bool:
    if not isinstance(value, str) or not value.startswith("sha256:"):
        return False
    digest = value.removeprefix("sha256:")
    return len(digest) == 64 and all(character in "0123456789abcdef" for character in digest)


def _unique(values: list[str] | tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(values))


@dataclass(frozen=True, slots=True)
class SourceArtifactIdentity:
    relative_name: str
    device: int
    inode: int
    size: int
    sha256: str


@dataclass(frozen=True, slots=True)
class ReviewedCoreSourceSnapshot:
    """Internal filesystem identity snapshot; never serialized or displayed."""

    directory_device: int
    directory_inode: int
    artifact_names: tuple[str, ...]
    artifact_identities: tuple[SourceArtifactIdentity, ...]
    run_manifest_hash: str


def _artifact_bytes_and_identity(
    run: Path, relative_name: str
) -> tuple[bytes, SourceArtifactIdentity]:
    path = run / relative_name
    try:
        before = path.lstat()
    except OSError as error:
        raise _fail("source_artifact_unavailable") from error
    if not stat.S_ISREG(before.st_mode):
        raise _fail("source_artifact_not_plain_file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as error:
        raise _fail("source_artifact_unavailable") from error
    try:
        opened = os.fstat(descriptor)
        if (
            opened.st_dev != before.st_dev
            or opened.st_ino != before.st_ino
            or not stat.S_ISREG(opened.st_mode)
        ):
            raise _fail("source_artifact_replaced_during_open")
        with os.fdopen(descriptor, "rb") as handle:
            descriptor = -1
            content = handle.read()
            after_read = os.fstat(handle.fileno())
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    try:
        after = path.lstat()
    except OSError as error:
        raise _fail("source_artifact_replaced_during_read") from error
    identity = (opened.st_dev, opened.st_ino, opened.st_size)
    if (
        (after_read.st_dev, after_read.st_ino, after_read.st_size) != identity
        or (after.st_dev, after.st_ino, after.st_size) != identity
        or not stat.S_ISREG(after.st_mode)
        or len(content) != opened.st_size
    ):
        raise _fail("source_artifact_replaced_during_read")
    digest = "sha256:" + hashlib.sha256(content).hexdigest()
    return content, SourceArtifactIdentity(
        relative_name=relative_name,
        device=opened.st_dev,
        inode=opened.st_ino,
        size=opened.st_size,
        sha256=digest,
    )


def capture_verified_reviewed_core_snapshot(
    run: Path,
    completed: CompletedReviewedCoreRun,
) -> ReviewedCoreSourceSnapshot:
    """Capture the exact verified run identity without following filesystem links."""
    try:
        directory_before = run.lstat()
    except OSError as error:
        raise _fail("source_directory_unavailable") from error
    if not stat.S_ISDIR(directory_before.st_mode):
        raise _fail("source_directory_not_plain")
    artifact_hashes = completed.prepared.manifest.get("artifact_hashes")
    if not isinstance(artifact_hashes, dict):
        raise _fail("source_manifest_artifact_hashes_required")
    expected_names = tuple(sorted((*artifact_hashes, RUN_FILENAME)))
    try:
        with os.scandir(run) as entries:
            entry_values = tuple(entries)
    except OSError as error:
        raise _fail("source_directory_inventory_failed") from error
    actual_names = tuple(sorted(item.name for item in entry_values))
    if actual_names != expected_names:
        raise _fail("source_artifact_set_changed")
    for entry in entry_values:
        try:
            entry_status = entry.stat(follow_symlinks=False)
        except OSError as error:
            raise _fail("source_artifact_inventory_failed") from error
        if not stat.S_ISREG(entry_status.st_mode):
            raise _fail("source_artifact_not_plain_file")

    identities: list[SourceArtifactIdentity] = []
    manifest_content: bytes | None = None
    for name in expected_names:
        content, identity = _artifact_bytes_and_identity(run, name)
        identities.append(identity)
        if name == RUN_FILENAME:
            manifest_content = content
        elif identity.sha256 != artifact_hashes.get(name):
            raise _fail("source_artifact_manifest_hash_mismatch")
    if manifest_content is None:
        raise _fail("source_manifest_missing")
    try:
        current_manifest = json.loads(manifest_content)
    except json.JSONDecodeError as error:
        raise _fail("source_manifest_invalid") from error
    if current_manifest != completed.prepared.manifest:
        raise _fail("source_manifest_changed")
    directory_after = run.lstat()
    if (
        not stat.S_ISDIR(directory_after.st_mode)
        or directory_after.st_dev != directory_before.st_dev
        or directory_after.st_ino != directory_before.st_ino
    ):
        raise _fail("source_directory_replaced_during_snapshot")
    return ReviewedCoreSourceSnapshot(
        directory_device=directory_before.st_dev,
        directory_inode=directory_before.st_ino,
        artifact_names=expected_names,
        artifact_identities=tuple(identities),
        run_manifest_hash="sha256:" + hashlib.sha256(manifest_content).hexdigest(),
    )


def assert_source_snapshot_unchanged(
    run: Path,
    completed: CompletedReviewedCoreRun,
    expected: ReviewedCoreSourceSnapshot,
) -> None:
    try:
        current = capture_verified_reviewed_core_snapshot(run, completed)
    except (OSError, ReviewedPatternWorkflowError) as error:
        raise _fail("source_snapshot_changed") from error
    if current != expected:
        raise _fail("source_snapshot_changed")


class DiscoveryRequestSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    request_id: str
    version: int
    request_kind: str
    human_request: str
    created_at: str
    scan_spec_id: str | None = None
    compiled_by: str

    @model_validator(mode="after")
    def validate_snapshot(self) -> "DiscoveryRequestSnapshot":
        DiscoveryRequest.from_dict(self.model_dump(mode="json"))
        return self


class ScanSpecSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    scan_spec_id: str
    version: str
    dimensions: tuple[str, ...]
    weights_version: str
    taxonomy_version: str
    query_constraints: dict[str, Any]
    spec_hash: str

    @model_validator(mode="after")
    def validate_snapshot(self) -> "ScanSpecSnapshot":
        value = self.model_dump(mode="json", exclude={"spec_hash"})
        spec = ScanSpec.from_dict(value)
        if self.spec_hash != spec.spec_hash:
            raise ValueError("scan spec snapshot hash mismatch")
        return self


class ScanRunSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    scan_run_id: str
    scan_spec_id: str
    pack_id: str
    adapter_version: str
    index_version: str
    counts: dict[str, int]
    input_hash: str
    result_hash: str
    source_class: str
    safe_demo_mode: bool
    versions: dict[str, str]
    hashes: dict[str, str]
    weights: dict[str, float]
    thresholds: dict[str, float | int]
    tie_breakers: tuple[str, ...]
    candidate_ids: tuple[str, ...]
    cluster_ids: tuple[str, ...]

    @model_validator(mode="after")
    def validate_snapshot(self) -> "ScanRunSnapshot":
        ScanRun.from_dict(self.model_dump(mode="json"))
        return self


class QuestionSource(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    discovery_request: DiscoveryRequestSnapshot
    scan_spec: ScanSpecSnapshot
    scan_run: ScanRunSnapshot
    reviewed_core_run_hash: str

    @model_validator(mode="after")
    def validate_lineage(self) -> "QuestionSource":
        if (
            self.discovery_request.scan_spec_id != self.scan_spec.scan_spec_id
            or self.scan_run.scan_spec_id != self.scan_spec.scan_spec_id
            or self.scan_run.scan_run_id == ""
            or not _is_hash(self.reviewed_core_run_hash)
        ):
            raise ValueError("question/scan snapshot lineage mismatch")
        return self


class ReviewProvenance(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    reviewed_core_run_hash: str
    review_session_id: str
    review_ledger_hash: str
    receipt_ids: tuple[str, ...]
    receipt_hashes: tuple[str, ...]
    approval_ids: tuple[str, ...]
    approval_hashes: tuple[str, ...]
    frozen_slice_ids: tuple[str, ...]
    frozen_slice_hashes: tuple[str, ...]
    evidence_review_status: Literal["approved_for_local_analysis"]
    workflow_review_status: Literal["not_started"]

    @model_validator(mode="after")
    def validate_hashes(self) -> "ReviewProvenance":
        values = (
            self.reviewed_core_run_hash,
            self.review_ledger_hash,
            *self.receipt_hashes,
            *self.approval_hashes,
            *self.frozen_slice_hashes,
        )
        if not all(_is_hash(value) for value in values):
            raise ValueError("review provenance hashes are invalid")
        return self


class WorkflowEvidenceLink(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    frozen_slice_id: str
    frozen_slice_hash: str
    episode_id: str
    episode_input_hash: str
    occurrence_id: str
    occurrence_input_hash: str
    candidate_id: str
    pseudonymous_conversation_id: str
    evidence_refs: tuple[str, ...]
    message_refs: tuple[str, ...]
    parser_note_path: str

    @model_validator(mode="after")
    def validate_link(self) -> "WorkflowEvidenceLink":
        validate_relative_markdown_path(self.parser_note_path)
        if not self.evidence_refs or not self.message_refs:
            raise ValueError("workflow evidence link requires evidence and message refs")
        if not all(
            _is_hash(value)
            for value in (
                self.frozen_slice_hash,
                self.episode_input_hash,
                self.occurrence_input_hash,
            )
        ):
            raise ValueError("workflow evidence link hashes are invalid")
        return self


class ReviewedWorkflowProposal(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    proposal_version: Literal["reviewed-workflow-proposal/1.0.0"]
    proposal_id: str
    question_source: QuestionSource
    review_provenance: ReviewProvenance
    assessment: VersionedPatternAssessment
    workflow_candidate: WorkflowCandidate
    evidence_links: tuple[WorkflowEvidenceLink, ...] = Field(min_length=2)
    proposal_hash: str

    @model_validator(mode="after")
    def validate_proposal(self) -> "ReviewedWorkflowProposal":
        if self.workflow_candidate.status != "proposed":
            raise ValueError("reviewed workflow proposal must remain proposed")
        if (
            self.question_source.reviewed_core_run_hash
            != self.review_provenance.reviewed_core_run_hash
        ):
            raise ValueError("workflow proposal reviewed-Core hash mismatch")
        if self.assessment.assessment_id != self.workflow_candidate.assessment_id:
            raise ValueError("workflow proposal assessment lineage mismatch")
        if (
            self.assessment.supporting_occurrence_ids
            != self.workflow_candidate.supporting_occurrence_ids
        ):
            raise ValueError("workflow proposal assessment support mismatch")
        occurrence_ids = tuple(item.occurrence_id for item in self.evidence_links)
        if occurrence_ids != self.workflow_candidate.supporting_occurrence_ids:
            raise ValueError("workflow proposal evidence order mismatch")
        if any(
            step.execution_mode != "proposal_only"
            for step in self.workflow_candidate.steps
        ):
            raise ValueError("workflow proposal steps must remain proposal_only")
        if self.proposal_hash != canonical_hash(self.hash_payload()):
            raise ValueError("workflow proposal hash mismatch")
        return self

    def hash_payload(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude={"proposal_hash"})

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class ObsidianRelation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    relation_type: Literal[
        "source_question",
        "derived_pattern",
        "source_pattern",
        "derived_workflow",
        "parser_conversation_note",
    ]
    target_id: str
    target_relative_path: str

    @model_validator(mode="after")
    def validate_target(self) -> "ObsidianRelation":
        if self.relation_type == "parser_conversation_note":
            validate_relative_markdown_path(self.target_relative_path)
        else:
            _validate_cpf_target_path(self.target_relative_path)
        return self


class MarkdownSectionDescriptor(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    section_key: str
    heading: str
    human_editable: bool = False


QUESTION_SECTIONS = (
    ("question", "# Question", False),
    ("review_status", "## Review status", False),
    ("derived_patterns", "## Derived patterns", False),
    ("proposed_workflows", "## Proposed workflows", False),
    ("provenance", "## Provenance", False),
    ("human_review_notes", "## Human review notes", True),
)
PATTERN_SECTIONS = (
    ("recurring_pattern", "# Recurring Pattern", False),
    ("assessment", "## Assessment", False),
    ("supporting_occurrences", "## Supporting occurrences", False),
    ("parser_conversation_notes", "## Parser conversation notes", False),
    ("related_question", "## Related question", False),
    ("proposed_workflows", "## Proposed workflows", False),
    ("provenance", "## Provenance", False),
    ("human_review_notes", "## Human review notes", True),
)
WORKFLOW_SECTIONS = (
    ("workflow_candidate", "# Workflow Candidate", False),
    ("status", "## Status", False),
    ("assessment", "## Assessment", False),
    ("steps", "## Steps", False),
    ("inputs", "## Inputs", False),
    ("outputs", "## Outputs", False),
    ("constraints", "## Constraints", False),
    ("supporting_evidence", "## Supporting evidence", False),
    ("parser_conversation_notes", "## Parser conversation notes", False),
    ("related_question_and_pattern", "## Related question and pattern", False),
    ("provenance", "## Provenance", False),
    ("human_review_notes", "## Human review notes", True),
)


class ObsidianNoteDescriptor(BaseModel):
    """Canonical logical note description; it is not rendered Markdown."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["cpf-obsidian-note-v1"]
    note_type: Literal["question", "recurring_pattern", "workflow_candidate"]
    note_id: str
    note_version: Literal[1]
    target_relative_path: str
    source_class: Literal["public-fixture", "private-validation"]
    data_lane: Literal["public", "private_validation"]
    artifact_status: Literal["reviewed_core_complete", "detected", "proposed"]
    human_review_status: Literal[
        "not_started", "in_review", "needs_revision", "accepted_for_followup", "rejected"
    ]
    reviewed_at: str | None = None
    review_labels: tuple[str, ...] = ()
    source_question_id: str
    source_scan_spec_id: str
    source_scan_spec_hash: str
    source_scan_run_id: str
    source_scan_result_hash: str
    source_review_session_id: str
    source_review_ledger_hash: str
    provenance_hash: str
    relations: tuple[ObsidianRelation, ...]
    supporting_occurrence_ids: tuple[str, ...]
    evidence_refs: tuple[str, ...]
    message_refs: tuple[str, ...]
    parser_note_paths: tuple[str, ...]
    sections: tuple[MarkdownSectionDescriptor, ...]
    editable_fields: tuple[str, ...]
    question_text: str | None = None
    derived_pattern_ids: tuple[str, ...] | None = None
    derived_workflow_ids: tuple[str, ...] | None = None
    pattern_id: str | None = None
    pattern_input_hash: str | None = None
    assessment_id: str | None = None
    assessment_status: str | None = None
    related_workflow_ids: tuple[str, ...] | None = None
    workflow_id: str | None = None
    workflow_version: int | None = None
    workflow_input_hash: str | None = None
    source_pattern_id: str | None = None
    execution_mode: Literal["proposal_only"] | None = None
    generated_content_hash: str

    @model_validator(mode="before")
    @classmethod
    def reject_explicit_nulls(cls, value: Any) -> Any:
        if isinstance(value, dict) and any(item is None for item in value.values()):
            raise ValueError(
                "descriptor optional fields must be absent rather than explicit null"
            )
        return value

    @model_validator(mode="after")
    def validate_descriptor(self) -> "ObsidianNoteDescriptor":
        if (self.source_class, self.data_lane) != (SOURCE_CLASS, DATA_LANE):
            raise ValueError("this bridge accepts only the public fixture data lane")
        _validate_cpf_target_path(self.target_relative_path)
        if self.human_review_status == "not_started":
            if self.reviewed_at is not None:
                raise ValueError("reviewed_at must be absent before review")
        elif self.reviewed_at is None:
            raise ValueError("reviewed_at is required after review starts")
        for value in (
            self.source_scan_spec_hash,
            self.source_scan_result_hash,
            self.source_review_ledger_hash,
            self.provenance_hash,
            self.generated_content_hash,
        ):
            if not _is_hash(value):
                raise ValueError("descriptor hashes must be namespaced SHA-256 values")
        if len(set(self.supporting_occurrence_ids)) != len(self.supporting_occurrence_ids):
            raise ValueError("descriptor occurrence ids must be unique")
        for values in (
            self.evidence_refs,
            self.message_refs,
            self.parser_note_paths,
            self.review_labels,
        ):
            if len(set(values)) != len(values):
                raise ValueError("descriptor collections must be canonically unique")
        for path in self.parser_note_paths:
            validate_relative_markdown_path(path)
        expected_sections = {
            "question": QUESTION_SECTIONS,
            "recurring_pattern": PATTERN_SECTIONS,
            "workflow_candidate": WORKFLOW_SECTIONS,
        }[self.note_type]
        if tuple(
            (item.section_key, item.heading, item.human_editable) for item in self.sections
        ) != expected_sections:
            raise ValueError("descriptor section contract mismatch")
        expected_relations = tuple(
            sorted(
                self.relations,
                key=lambda item: (RELATION_ORDER[item.relation_type], item.target_id),
            )
        )
        if self.relations != expected_relations:
            raise ValueError("descriptor relations are not canonical")
        if self.editable_fields != EDITABLE_FIELDS:
            raise ValueError("descriptor editable fields drifted")
        self._validate_specific_fields()
        if self.generated_content_hash != _descriptor_generated_hash(self):
            raise ValueError("descriptor generated content hash mismatch")
        if _contains_null(self.to_dict()):
            raise ValueError("serialized descriptor must not contain null")
        return self

    def _validate_specific_fields(self) -> None:
        fields = {
            "question_text": self.question_text,
            "derived_pattern_ids": self.derived_pattern_ids,
            "derived_workflow_ids": self.derived_workflow_ids,
            "pattern_id": self.pattern_id,
            "pattern_input_hash": self.pattern_input_hash,
            "assessment_id": self.assessment_id,
            "assessment_status": self.assessment_status,
            "related_workflow_ids": self.related_workflow_ids,
            "workflow_id": self.workflow_id,
            "workflow_version": self.workflow_version,
            "workflow_input_hash": self.workflow_input_hash,
            "source_pattern_id": self.source_pattern_id,
            "execution_mode": self.execution_mode,
        }
        allowed = {
            "question": {"question_text", "derived_pattern_ids", "derived_workflow_ids"},
            "recurring_pattern": {
                "pattern_id",
                "pattern_input_hash",
                "assessment_id",
                "assessment_status",
                "related_workflow_ids",
            },
            "workflow_candidate": {
                "workflow_id",
                "workflow_version",
                "workflow_input_hash",
                "source_pattern_id",
                "assessment_id",
                "assessment_status",
                "execution_mode",
            },
        }[self.note_type]
        if any(value is None for name, value in fields.items() if name in allowed):
            raise ValueError("descriptor required type-specific field is absent")
        if any(value is not None for name, value in fields.items() if name not in allowed):
            raise ValueError("descriptor contains an inapplicable type-specific field")
        expected_status = {
            "question": "reviewed_core_complete",
            "recurring_pattern": "detected",
            "workflow_candidate": "proposed",
        }[self.note_type]
        if self.artifact_status != expected_status:
            raise ValueError("descriptor artifact status does not match note type")
        if self.note_type == "question":
            if self.note_id != self.source_question_id or not self.question_text:
                raise ValueError("question descriptor identity mismatch")
        elif self.note_type == "recurring_pattern":
            if self.note_id != self.pattern_id or len(self.supporting_occurrence_ids) < 2:
                raise ValueError("pattern descriptor identity or support mismatch")
        elif (
            self.note_id != self.workflow_id
            or len(self.supporting_occurrence_ids) < 2
            or self.execution_mode != "proposal_only"
        ):
            raise ValueError("workflow descriptor identity or support mismatch")

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude_none=True)


def _contains_null(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, dict):
        return any(_contains_null(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_null(item) for item in value)
    return False


def _validate_cpf_target_path(value: str) -> None:
    path = PurePosixPath(value)
    if (
        not value
        or path.is_absolute()
        or "\\" in value
        or any(part in {"", ".", ".."} for part in path.parts)
        or any(ord(character) < 32 or ord(character) == 127 for character in value)
        or not value.startswith("50_Pattern_Forge/")
        or path.suffix != ".md"
    ):
        raise ValueError("CPF note target must be a safe canonical relative Markdown path")


def _descriptor_generated_hash(value: ObsidianNoteDescriptor) -> str:
    payload = value.model_dump(mode="json", exclude_none=True)
    payload.pop("generated_content_hash", None)
    payload.pop("human_review_status", None)
    payload.pop("reviewed_at", None)
    payload.pop("review_labels", None)
    return canonical_hash(payload)


def _descriptor(data: dict[str, Any]) -> ObsidianNoteDescriptor:
    provisional = {**data, "generated_content_hash": "sha256:" + "0" * 64}
    temporary = ObsidianNoteDescriptor.model_construct(**provisional)
    return ObsidianNoteDescriptor(
        **{**data, "generated_content_hash": _descriptor_generated_hash(temporary)}
    )


@dataclass(frozen=True, slots=True)
class ReviewedPatternWorkflowResult:
    source: CompletedReviewedCoreRun
    detection: PatternDetectionResult
    assessments: tuple[VersionedPatternAssessment, ...]
    workflow_derivations: tuple[WorkflowDerivationResult, ...]
    workflows: tuple[WorkflowCandidate, ...]
    proposals: tuple[ReviewedWorkflowProposal, ...]
    note_descriptors: tuple[ObsidianNoteDescriptor, ...]
    result_hash: str


def _load_config(root: Path, name: str) -> dict[str, Any]:
    value = json.loads((root / "configs" / name).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise _fail("configuration_object_required")
    return value


def _question_source(source: CompletedReviewedCoreRun) -> QuestionSource:
    prepared = source.prepared
    return QuestionSource(
        discovery_request=DiscoveryRequestSnapshot(**prepared.request.to_dict()),
        scan_spec=ScanSpecSnapshot(
            **prepared.scan_spec.to_dict(), spec_hash=prepared.scan_spec.spec_hash
        ),
        scan_run=ScanRunSnapshot(**prepared.scan_run.to_dict()),
        reviewed_core_run_hash=prepared.manifest["run_hash"],
    )


def _review_provenance(source: CompletedReviewedCoreRun) -> ReviewProvenance:
    prepared = source.prepared
    return ReviewProvenance(
        reviewed_core_run_hash=prepared.manifest["run_hash"],
        review_session_id=prepared.session.review_session_id,
        review_ledger_hash=prepared.ledger.ledger_hash,
        receipt_ids=tuple(item.receipt_id for item in source.receipts),
        receipt_hashes=tuple(item.receipt_hash for item in source.receipts),
        approval_ids=tuple(item.approval_id for item in source.approvals),
        approval_hashes=tuple(item.approval_hash for item in source.approvals),
        frozen_slice_ids=tuple(item.slice_id for item in source.frozen_slices),
        frozen_slice_hashes=tuple(item.slice_hash for item in source.frozen_slices),
        evidence_review_status="approved_for_local_analysis",
        workflow_review_status="not_started",
    )


def _evidence_links(source: CompletedReviewedCoreRun) -> dict[str, WorkflowEvidenceLink]:
    prepared = source.prepared
    records: dict[str, dict[str, Any]] = {}
    slices_by_conversation = {}
    for frozen_slice in source.frozen_slices:
        for record in frozen_slice.records:
            conversation_id = record["pseudonymous_conversation_id"]
            records[conversation_id] = record
            slices_by_conversation[conversation_id] = frozen_slice
    candidates = {item.candidate_id: item for item in prepared.candidates}
    note_links = {item.candidate_id: item for item in prepared.note_links}
    episodes = {item.episode_id: item for item in source.episodes}
    candidate_order = {
        item: index
        for index, item in enumerate(prepared.session.ordered_candidate_ids)
    }
    by_occurrence: dict[str, WorkflowEvidenceLink] = {}
    for occurrence in source.occurrences:
        episode = episodes[occurrence.episode_id]
        record = records.get(occurrence.pseudonymous_conversation_id)
        if record is None:
            raise _fail("occurrence_record_unresolved")
        frozen_slice = slices_by_conversation[occurrence.pseudonymous_conversation_id]
        candidate_id = record["candidate_id"]
        candidate = candidates.get(candidate_id)
        note_link = note_links.get(candidate_id)
        if candidate is None or note_link is None or candidate_id not in candidate_order:
            raise _fail("occurrence_candidate_note_unresolved")
        by_occurrence[occurrence.occurrence_id] = WorkflowEvidenceLink(
            frozen_slice_id=frozen_slice.slice_id,
            frozen_slice_hash=frozen_slice.slice_hash,
            episode_id=episode.episode_id,
            episode_input_hash=episode.input_hash,
            occurrence_id=occurrence.occurrence_id,
            occurrence_input_hash=occurrence.input_hash,
            candidate_id=candidate_id,
            pseudonymous_conversation_id=occurrence.pseudonymous_conversation_id,
            evidence_refs=candidate.evidence_refs,
            message_refs=episode.message_refs,
            parser_note_path=note_link.relative_note_path,
        )
    return by_occurrence


def _proposal(
    workflow: WorkflowCandidate,
    assessment: VersionedPatternAssessment,
    *,
    question: QuestionSource,
    review: ReviewProvenance,
    evidence_by_occurrence: dict[str, WorkflowEvidenceLink],
) -> ReviewedWorkflowProposal:
    links = tuple(evidence_by_occurrence[item] for item in workflow.supporting_occurrence_ids)
    seed = {
        "proposal_version": PROPOSAL_VERSION,
        "workflow_id": workflow.workflow_id,
        "workflow_input_hash": workflow.input_hash,
        "reviewed_core_run_hash": review.reviewed_core_run_hash,
    }
    proposal_id = "reviewed-proposal-" + canonical_hash(seed).removeprefix("sha256:")[:16]
    data = {
        "proposal_version": PROPOSAL_VERSION,
        "proposal_id": proposal_id,
        "question_source": question,
        "review_provenance": review,
        "assessment": assessment,
        "workflow_candidate": workflow,
        "evidence_links": links,
    }
    temporary = ReviewedWorkflowProposal.model_construct(
        **data, proposal_hash="sha256:" + "0" * 64
    )
    return ReviewedWorkflowProposal(
        **data, proposal_hash=canonical_hash(temporary.hash_payload())
    )


def _validate_proposal_against_source(
    proposal: ReviewedWorkflowProposal,
    source: CompletedReviewedCoreRun,
) -> None:
    prepared = source.prepared
    if (
        proposal.question_source.discovery_request.model_dump(mode="json")
        != prepared.request.to_dict()
        or proposal.question_source.scan_spec.model_dump(
            mode="json", exclude={"spec_hash"}
        )
        != prepared.scan_spec.to_dict()
        or proposal.question_source.scan_spec.spec_hash != prepared.scan_spec.spec_hash
        or proposal.question_source.scan_run.model_dump(mode="json")
        != prepared.scan_run.to_dict()
        or proposal.question_source.reviewed_core_run_hash
        != prepared.manifest["run_hash"]
    ):
        raise _fail("proposal_question_scan_lineage_mismatch")
    expected_review = _review_provenance(source)
    if proposal.review_provenance.model_dump(
        mode="json"
    ) != expected_review.model_dump(mode="json"):
        raise _fail("proposal_review_provenance_mismatch")
    occurrences = {item.occurrence_id: item for item in source.occurrences}
    episodes = {item.episode_id: item for item in source.episodes}
    candidates = {item.candidate_id: item for item in prepared.candidates}
    note_links = {item.candidate_id: item for item in prepared.note_links}
    slice_records = {
        record["pseudonymous_conversation_id"]: (frozen_slice, record)
        for frozen_slice in source.frozen_slices
        for record in frozen_slice.records
    }
    for link in proposal.evidence_links:
        occurrence = occurrences.get(link.occurrence_id)
        episode = episodes.get(link.episode_id)
        candidate = candidates.get(link.candidate_id)
        note_link = note_links.get(link.candidate_id)
        slice_record = slice_records.get(link.pseudonymous_conversation_id)
        if occurrence is None or episode is None or candidate is None or note_link is None:
            raise _fail("proposal_evidence_lineage_unresolved")
        if slice_record is None:
            raise _fail("proposal_slice_lineage_unresolved")
        frozen_slice, record = slice_record
        if (
            occurrence.episode_id != episode.episode_id
            or occurrence.pseudonymous_conversation_id
            != link.pseudonymous_conversation_id
            or occurrence.input_hash != link.occurrence_input_hash
            or episode.pseudonymous_conversation_id
            != link.pseudonymous_conversation_id
            or episode.input_hash != link.episode_input_hash
            or episode.message_refs != link.message_refs
            or frozen_slice.slice_id != link.frozen_slice_id
            or frozen_slice.slice_hash != link.frozen_slice_hash
            or record.get("candidate_id") != link.candidate_id
            or candidate.evidence_refs != link.evidence_refs
            or note_link.relative_note_path != link.parser_note_path
        ):
            raise _fail("proposal_evidence_lineage_mismatch")


def _sections(values: tuple[tuple[str, str, bool], ...]) -> tuple[MarkdownSectionDescriptor, ...]:
    return tuple(
        MarkdownSectionDescriptor(section_key=key, heading=heading, human_editable=editable)
        for key, heading, editable in values
    )


def _cpf_path(note_type: str, note_id: str) -> str:
    folder = {
        "question": "Questions",
        "recurring_pattern": "Patterns",
        "workflow_candidate": "Workflows",
    }[note_type]
    value = f"50_Pattern_Forge/{folder}/{note_id}.md"
    _validate_cpf_target_path(value)
    return value


def _relations(values: list[ObsidianRelation]) -> tuple[ObsidianRelation, ...]:
    return tuple(
        sorted(values, key=lambda item: (RELATION_ORDER[item.relation_type], item.target_id))
    )


def _descriptor_common(
    source: CompletedReviewedCoreRun,
    *,
    note_type: str,
    note_id: str,
    artifact_status: str,
    provenance_hash: str,
    relations: tuple[ObsidianRelation, ...],
    occurrence_ids: tuple[str, ...],
    evidence_links: tuple[WorkflowEvidenceLink, ...],
    sections: tuple[MarkdownSectionDescriptor, ...],
) -> dict[str, Any]:
    prepared = source.prepared
    return {
        "contract_version": OBSIDIAN_NOTE_CONTRACT,
        "note_type": note_type,
        "note_id": note_id,
        "note_version": 1,
        "target_relative_path": _cpf_path(note_type, note_id),
        "source_class": SOURCE_CLASS,
        "data_lane": DATA_LANE,
        "artifact_status": artifact_status,
        "human_review_status": "not_started",
        "review_labels": (),
        "source_question_id": prepared.request.request_id,
        "source_scan_spec_id": prepared.scan_spec.scan_spec_id,
        "source_scan_spec_hash": prepared.scan_spec.spec_hash,
        "source_scan_run_id": prepared.scan_run.scan_run_id,
        "source_scan_result_hash": prepared.scan_run.result_hash,
        "source_review_session_id": prepared.session.review_session_id,
        "source_review_ledger_hash": prepared.ledger.ledger_hash,
        "provenance_hash": provenance_hash,
        "relations": relations,
        "supporting_occurrence_ids": occurrence_ids,
        "evidence_refs": _unique([ref for item in evidence_links for ref in item.evidence_refs]),
        "message_refs": _unique([ref for item in evidence_links for ref in item.message_refs]),
        "parser_note_paths": _unique([item.parser_note_path for item in evidence_links]),
        "sections": sections,
        "editable_fields": EDITABLE_FIELDS,
    }


def _build_note_descriptors(
    source: CompletedReviewedCoreRun,
    detection: PatternDetectionResult,
    assessments: tuple[VersionedPatternAssessment, ...],
    workflows: tuple[WorkflowCandidate, ...],
    proposals: tuple[ReviewedWorkflowProposal, ...],
    evidence_by_occurrence: dict[str, WorkflowEvidenceLink],
) -> tuple[ObsidianNoteDescriptor, ...]:
    prepared = source.prepared
    assessment_by_pattern = {item.pattern_id: item for item in assessments}
    workflows_by_pattern: dict[str, tuple[WorkflowCandidate, ...]] = {}
    for pattern in detection.patterns:
        workflows_by_pattern[pattern.pattern_id] = tuple(
            item for item in workflows if item.source_pattern_id == pattern.pattern_id
        )
    all_occurrence_ids = tuple(item.occurrence_id for item in source.occurrences)
    all_links = tuple(evidence_by_occurrence[item] for item in all_occurrence_ids)
    question_relations = _relations(
        [
            *(
                ObsidianRelation(
                    relation_type="derived_pattern",
                    target_id=item.pattern_id,
                    target_relative_path=_cpf_path("recurring_pattern", item.pattern_id),
                )
                for item in detection.patterns
            ),
            *(
                ObsidianRelation(
                    relation_type="derived_workflow",
                    target_id=item.workflow_id,
                    target_relative_path=_cpf_path("workflow_candidate", item.workflow_id),
                )
                for item in workflows
            ),
        ]
    )
    question_data = _descriptor_common(
        source,
        note_type="question",
        note_id=prepared.request.request_id,
        artifact_status="reviewed_core_complete",
        provenance_hash=canonical_hash(
            {
                "request": prepared.request.to_dict(),
                "scan_spec": prepared.scan_spec.to_dict(),
                "scan_run": prepared.scan_run.to_dict(),
                "review_ledger_hash": prepared.ledger.ledger_hash,
                "source_class": SOURCE_CLASS,
                "data_lane": DATA_LANE,
            }
        ),
        relations=question_relations,
        occurrence_ids=all_occurrence_ids,
        evidence_links=all_links,
        sections=_sections(QUESTION_SECTIONS),
    )
    descriptors = [
        _descriptor(
            {
                **question_data,
                "question_text": prepared.request.human_request,
                "derived_pattern_ids": tuple(item.pattern_id for item in detection.patterns),
                "derived_workflow_ids": tuple(item.workflow_id for item in workflows),
            }
        )
    ]

    for pattern in detection.patterns:
        assessment = assessment_by_pattern[pattern.pattern_id]
        pattern_workflows = workflows_by_pattern[pattern.pattern_id]
        links = tuple(evidence_by_occurrence[item] for item in pattern.occurrence_ids)
        relations = _relations(
            [
                ObsidianRelation(
                    relation_type="source_question",
                    target_id=prepared.request.request_id,
                    target_relative_path=_cpf_path("question", prepared.request.request_id),
                ),
                *(
                    ObsidianRelation(
                        relation_type="derived_workflow",
                        target_id=item.workflow_id,
                        target_relative_path=_cpf_path("workflow_candidate", item.workflow_id),
                    )
                    for item in pattern_workflows
                ),
                *(
                    ObsidianRelation(
                        relation_type="parser_conversation_note",
                        target_id=item.candidate_id,
                        target_relative_path=item.parser_note_path,
                    )
                    for item in links
                ),
            ]
        )
        common = _descriptor_common(
            source,
            note_type="recurring_pattern",
            note_id=pattern.pattern_id,
            artifact_status="detected",
            provenance_hash=canonical_hash(
                {
                    "pattern": pattern.to_dict(),
                    "assessment": assessment.to_dict(),
                    "reviewed_core_run_hash": prepared.manifest["run_hash"],
                    "source_class": SOURCE_CLASS,
                    "data_lane": DATA_LANE,
                }
            ),
            relations=relations,
            occurrence_ids=pattern.occurrence_ids,
            evidence_links=links,
            sections=_sections(PATTERN_SECTIONS),
        )
        descriptors.append(
            _descriptor(
                {
                    **common,
                    "pattern_id": pattern.pattern_id,
                    "pattern_input_hash": pattern.input_hash,
                    "assessment_id": assessment.assessment_id,
                    "assessment_status": assessment.status,
                    "related_workflow_ids": tuple(item.workflow_id for item in pattern_workflows),
                }
            )
        )

    proposal_by_workflow = {item.workflow_candidate.workflow_id: item for item in proposals}
    for workflow in workflows:
        proposal = proposal_by_workflow[workflow.workflow_id]
        links = proposal.evidence_links
        relations = _relations(
            [
                ObsidianRelation(
                    relation_type="source_question",
                    target_id=prepared.request.request_id,
                    target_relative_path=_cpf_path("question", prepared.request.request_id),
                ),
                ObsidianRelation(
                    relation_type="source_pattern",
                    target_id=workflow.source_pattern_id,
                    target_relative_path=_cpf_path(
                        "recurring_pattern", workflow.source_pattern_id
                    ),
                ),
                *(
                    ObsidianRelation(
                        relation_type="parser_conversation_note",
                        target_id=item.candidate_id,
                        target_relative_path=item.parser_note_path,
                    )
                    for item in links
                ),
            ]
        )
        common = _descriptor_common(
            source,
            note_type="workflow_candidate",
            note_id=workflow.workflow_id,
            artifact_status="proposed",
            provenance_hash=canonical_hash(
                {
                    "proposal_hash": proposal.proposal_hash,
                    "workflow_input_hash": workflow.input_hash,
                    "reviewed_core_run_hash": prepared.manifest["run_hash"],
                    "source_class": SOURCE_CLASS,
                    "data_lane": DATA_LANE,
                }
            ),
            relations=relations,
            occurrence_ids=workflow.supporting_occurrence_ids,
            evidence_links=links,
            sections=_sections(WORKFLOW_SECTIONS),
        )
        descriptors.append(
            _descriptor(
                {
                    **common,
                    "workflow_id": workflow.workflow_id,
                    "workflow_version": workflow.version,
                    "workflow_input_hash": workflow.input_hash,
                    "source_pattern_id": workflow.source_pattern_id,
                    "assessment_id": workflow.assessment_id,
                    "assessment_status": proposal.assessment.status,
                    "execution_mode": "proposal_only",
                }
            )
        )
    return tuple(
        sorted(
            descriptors,
            key=lambda item: (
                {"question": 0, "recurring_pattern": 1, "workflow_candidate": 2}[
                    item.note_type
                ],
                item.note_id,
            ),
        )
    )


def derive_reviewed_pattern_workflow(
    completed_run: CompletedReviewedCoreRun,
    *,
    repository_root: Path,
) -> ReviewedPatternWorkflowResult:
    if not safe_demo_mode_enabled():
        raise _fail("safe_demo_mode_required")
    root = repository_root.resolve()
    similarity = _load_config(root, "pattern_similarity.v1.json")
    detection_policy = _load_config(root, "detection_policy.v1.json")
    assessment_rules = _load_config(root, "assessment_rules.v1.json")
    workflow_rules = _load_config(root, "workflow_derivation_rules.v1.json")
    occurrences = completed_run.occurrences
    detection = detect_recurring_patterns(
        occurrences,
        similarity_config=similarity,
        detection_policy=detection_policy,
    )
    occurrence_by_id = {item.occurrence_id: item for item in occurrences}
    assessments = tuple(
        assess_pattern(pattern, occurrence_by_id, rules=assessment_rules)
        for pattern in sorted(detection.patterns, key=lambda item: item.pattern_id)
    )
    patterns_by_id = {item.pattern_id: item for item in detection.patterns}
    derivations = tuple(
        derive_workflow_candidate(
            assessment,
            patterns_by_id[assessment.pattern_id],
            occurrence_by_id,
            rules=workflow_rules,
        )
        for assessment in assessments
    )
    workflows = tuple(
        sorted(
            (item.candidate for item in derivations if item.candidate is not None),
            key=lambda item: item.workflow_id,
        )
    )
    question = _question_source(completed_run)
    review = _review_provenance(completed_run)
    evidence_by_occurrence = _evidence_links(completed_run)
    assessments_by_id = {item.assessment_id: item for item in assessments}
    proposal_values = []
    for workflow in workflows:
        proposal = _proposal(
            workflow,
            assessments_by_id[workflow.assessment_id],
            question=question,
            review=review,
            evidence_by_occurrence=evidence_by_occurrence,
        )
        _validate_proposal_against_source(proposal, completed_run)
        proposal_values.append(proposal)
    proposals = tuple(proposal_values)
    descriptors = _build_note_descriptors(
        completed_run,
        detection,
        assessments,
        workflows,
        proposals,
        evidence_by_occurrence,
    )
    result_hash = canonical_hash(
        {
            "bridge_version": BRIDGE_VERSION,
            "reviewed_core_run_hash": completed_run.prepared.manifest["run_hash"],
            "patterns": [item.to_dict() for item in detection.patterns],
            "assessments": [item.to_dict() for item in assessments],
            "workflow_derivation_reports": [
                item.report()
                for item in sorted(
                    derivations, key=lambda value: value.assessment_id
                )
            ],
            "workflows": [item.to_dict() for item in workflows],
            "proposals": [item.to_dict() for item in proposals],
            "note_descriptors": [item.to_dict() for item in descriptors],
        }
    )
    return ReviewedPatternWorkflowResult(
        source=completed_run,
        detection=detection,
        assessments=assessments,
        workflow_derivations=derivations,
        workflows=workflows,
        proposals=proposals,
        note_descriptors=descriptors,
        result_hash=result_hash,
    )


def _pattern_summary(result: ReviewedPatternWorkflowResult) -> dict[str, Any]:
    return {
        "detector_version": DETECTOR_VERSION,
        "detector_input_hash": result.detection.detector_input_hash,
        "eligible_occurrence_ids": list(result.detection.eligible_occurrence_ids),
        "ineligible_occurrences": {
            key: list(value)
            for key, value in sorted(result.detection.ineligible_reasons.items())
        },
        "pairwise_comparisons": [item.to_dict() for item in result.detection.comparisons],
        "pattern_count": len(result.detection.patterns),
        "pattern_hash": canonical_hash(
            [item.to_dict() for item in result.detection.patterns]
        ),
        "workflow_derivation_reports": [
            item.report()
            for item in sorted(
                result.workflow_derivations, key=lambda value: value.assessment_id
            )
        ],
    }


def _jsonl(values: tuple[Any, ...]) -> str:
    return "".join(canonical_json(item.to_dict()) + "\n" for item in values)


def rendered_outputs(result: ReviewedPatternWorkflowResult) -> dict[str, str]:
    partial = {
        "pattern_detection_summary.json": pretty_json(_pattern_summary(result)),
        "recurring_patterns.jsonl": _jsonl(result.detection.patterns),
        "pattern_assessments.jsonl": _jsonl(result.assessments),
        "workflow_candidates.jsonl": _jsonl(result.workflows),
        "reviewed_workflow_proposals.jsonl": _jsonl(result.proposals),
        "obsidian_note_descriptors.jsonl": _jsonl(result.note_descriptors),
    }
    output_hashes = {
        name: "sha256:" + hashlib.sha256(content.encode("utf-8")).hexdigest()
        for name, content in sorted(partial.items())
    }
    prepared = result.source.prepared
    lineage = {
        "contract_version": BRIDGE_VERSION,
        "source_class": SOURCE_CLASS,
        "data_lane": DATA_LANE,
        "reviewed_core_run_hash": prepared.manifest["run_hash"],
        "discovery_request_id": prepared.request.request_id,
        "scan_spec_id": prepared.scan_spec.scan_spec_id,
        "scan_spec_hash": prepared.scan_spec.spec_hash,
        "scan_run_id": prepared.scan_run.scan_run_id,
        "scan_result_hash": prepared.scan_run.result_hash,
        "review_session_id": prepared.session.review_session_id,
        "review_ledger_hash": prepared.ledger.ledger_hash,
        "receipt_ids": [item.receipt_id for item in result.source.receipts],
        "receipt_hashes": [item.receipt_hash for item in result.source.receipts],
        "approval_ids": [item.approval_id for item in result.source.approvals],
        "approval_hashes": [item.approval_hash for item in result.source.approvals],
        "frozen_slice_ids": [item.slice_id for item in result.source.frozen_slices],
        "frozen_slice_hashes": [item.slice_hash for item in result.source.frozen_slices],
        "episode_input_hashes": [item.input_hash for item in result.source.episodes],
        "occurrence_input_hashes": [item.input_hash for item in result.source.occurrences],
        "pattern_input_hashes": [item.input_hash for item in result.detection.patterns],
        "assessment_ids": [item.assessment_id for item in result.assessments],
        "workflow_input_hashes": [item.input_hash for item in result.workflows],
        "proposal_hashes": [item.proposal_hash for item in result.proposals],
        "note_descriptor_hashes": [
            item.generated_content_hash for item in result.note_descriptors
        ],
        "output_hashes": output_hashes,
        "counts": {
            "occurrences": len(result.source.occurrences),
            "patterns": len(result.detection.patterns),
            "assessments": len(result.assessments),
            "workflow_candidates": len(result.workflows),
            "obsidian_note_descriptors": len(result.note_descriptors),
        },
        "result_hash": result.result_hash,
        "provider_call_performed": False,
        "evidence_review_status": "approved_for_local_analysis",
        "workflow_review_status": "not_started",
        "approved_workflow_status": "not_created",
        "skill_candidate_status": "not_created",
    }
    outputs = {**partial, "lineage_manifest.json": pretty_json(lineage)}
    if tuple(outputs) != OUTPUT_FILES:
        raise _fail("output_layout_drifted")
    return outputs


def _publication_checkpoint(stage: str) -> None:
    """Test seam immediately before the exclusive publication commit."""


def _rename_directory_noreplace(source: Path, destination: Path) -> None:
    """Atomically publish a directory only when the destination is absent."""
    library = ctypes.CDLL(None, use_errno=True)
    source_bytes = os.fsencode(source)
    destination_bytes = os.fsencode(destination)
    if sys.platform == "darwin":
        rename = getattr(library, "renamex_np", None)
        if rename is None:
            raise _fail("exclusive_publication_unavailable")
        rename.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
        rename.restype = ctypes.c_int
        result = rename(source_bytes, destination_bytes, 0x00000004)  # RENAME_EXCL
    elif sys.platform.startswith("linux"):
        rename = getattr(library, "renameat2", None)
        if rename is None:
            raise _fail("exclusive_publication_unavailable")
        rename.argtypes = [
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_uint,
        ]
        rename.restype = ctypes.c_int
        result = rename(-100, source_bytes, -100, destination_bytes, 0x00000001)
    else:
        raise _fail("exclusive_publication_unavailable")
    if result == 0:
        return
    error_number = ctypes.get_errno()
    if error_number in {errno.EEXIST, errno.ENOTEMPTY}:
        raise _fail("output_collision")
    raise _fail("exclusive_publication_failed") from OSError(
        error_number, os.strerror(error_number)
    )


def write_outputs_atomically(
    result: ReviewedPatternWorkflowResult,
    *,
    review_run: Path,
    output_directory: Path,
    repository_root: Path,
    source_snapshot: ReviewedCoreSourceSnapshot,
) -> tuple[str, ...]:
    source, output = validate_cli_paths(review_run, output_directory, repository_root)
    assert_source_snapshot_unchanged(source, result.source, source_snapshot)
    temporary = Path(tempfile.mkdtemp(prefix=f".{output.name}.tmp-", dir=output.parent))
    published = False
    try:
        os.chmod(temporary, 0o700)
        for name, content in rendered_outputs(result).items():
            target = temporary / name
            descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(content.encode("utf-8"))
                handle.flush()
                os.fsync(handle.fileno())
        assert_source_snapshot_unchanged(source, result.source, source_snapshot)
        _publication_checkpoint("before_exclusive_publish")
        _rename_directory_noreplace(temporary, output)
        published = True
    finally:
        if not published:
            shutil.rmtree(temporary, ignore_errors=True)
    return OUTPUT_FILES


def run_reviewed_pattern_workflow(
    *,
    review_run: Path,
    output_directory: Path,
    repository_root: Path,
    lane: str,
) -> dict[str, Any]:
    if lane != PUBLIC_LANE:
        raise _fail("public_fixture_lane_required")
    if not safe_demo_mode_enabled():
        raise _fail("safe_demo_mode_required")
    source, output = validate_cli_paths(review_run, output_directory, repository_root)
    completed = load_completed_reviewed_core_run(source, repository_root=repository_root)
    source_snapshot = capture_verified_reviewed_core_snapshot(source, completed)
    result = derive_reviewed_pattern_workflow(completed, repository_root=repository_root)
    assert_source_snapshot_unchanged(source, completed, source_snapshot)
    files = write_outputs_atomically(
        result,
        review_run=source,
        output_directory=output,
        repository_root=repository_root,
        source_snapshot=source_snapshot,
    )
    return {
        "operation": "derive_reviewed_pattern_workflow",
        "status": "complete",
        "result_hash": result.result_hash,
        "pattern_count": len(result.detection.patterns),
        "assessment_count": len(result.assessments),
        "workflow_candidate_count": len(result.workflows),
        "obsidian_note_descriptor_count": len(result.note_descriptors),
        "output_file_count": len(files),
        "provider_call_performed": False,
        "workflow_review_status": "not_started",
        "approved_workflow_status": "not_created",
        "skill_candidate_status": "not_created",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    derive = subparsers.add_parser("derive")
    derive.add_argument("--lane", required=True)
    derive.add_argument("--review-run", type=Path, required=True)
    derive.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    repository_root = Path(__file__).resolve().parents[2]
    try:
        report = run_reviewed_pattern_workflow(
            review_run=args.review_run,
            output_directory=args.output,
            repository_root=repository_root,
            lane=args.lane,
        )
    except (
        OSError,
        PublicReviewedCoreSliceError,
        ReviewedPatternWorkflowError,
        ValueError,
    ) as error:
        parser.error(str(error))
    print(canonical_json(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
