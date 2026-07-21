"""Public synthetic question-reviewed product demonstration orchestration.

This module materializes a deterministic external copy of the vendored Parser
V1.4 example, performs one question-driven scan, records explicit review
events, and projects an already-completed reviewed-Core run into proposed
patterns and workflows.  It never writes the vendored snapshot or Obsidian.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from pathlib import PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from conversation_pattern_forge.adapters.parser_pack_v14 import (
    PACK_SCHEMA,
    ParserPackV14Error,
    read_parser_pack_v14,
    validate_conversation_note_relative_path,
)
from conversation_pattern_forge.privacy.sharing_policy import safe_demo_mode_enabled
from conversation_pattern_forge.public_reviewed_core_slice import (
    CompletedReviewedCoreRun,
    PreparedReviewRun,
    PublicReviewedCoreSliceError,
    _load_prepared_run,
    _rename_directory_noreplace,
    continue_reviewed_core_run,
    load_completed_reviewed_core_run,
    prepare_reviewed_core_run,
    record_review_event,
)
from conversation_pattern_forge.reviewed_pattern_workflow import (
    ReviewedPatternWorkflowResult,
    derive_reviewed_pattern_workflow,
)
from conversation_pattern_forge.serialization import canonical_hash, canonical_json


PROFILE_VERSION = "question-reviewed-product-demo-profile/1.0.0"
DEMO_VERSION = "question-reviewed-product-demo/1.0.0"
PUBLIC_LANE = "public-fixture"
PUBLIC_SYNTHETIC_DEMO_QUESTIONS = (
    "Find reusable prompt drafting workflows",
    "Find synthetic prompt comparisons and renderer selection workflows",
)
DEFAULT_PUBLIC_SYNTHETIC_DEMO_QUESTION = PUBLIC_SYNTHETIC_DEMO_QUESTIONS[0]
SNAPSHOT_RELATIVE_PATH = Path(
    "contracts/upstream/parser/openai-obsidian-pack-v1.4/synthetic-example/pack"
)
PROFILE_RELATIVE_PATH = Path(
    "fixtures/synthetic/question_reviewed_product_demo_profile.v1.json"
)


class QuestionReviewedProductDemoError(ValueError):
    """Console-safe public-demo failure."""


def _fail(code: str) -> QuestionReviewedProductDemoError:
    return QuestionReviewedProductDemoError(f"question_reviewed_product_demo:{code}")


class DemoTransformation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    conversation_id: str = Field(min_length=1, max_length=160)
    node_id: str = Field(min_length=1, max_length=160)
    expected_message_id: str = Field(min_length=1, max_length=160)
    expected_original_text: str = Field(min_length=1, max_length=500)
    replacement_message_text: str = Field(min_length=1, max_length=500)
    relative_note_path: str
    replacement_note_markdown: str = Field(min_length=1, max_length=12_000)

    @field_validator(
        "conversation_id",
        "node_id",
        "expected_message_id",
        "expected_original_text",
        "replacement_message_text",
    )
    @classmethod
    def validate_plain_text(cls, value: str) -> str:
        if value != value.strip() or any(ord(character) < 32 for character in value):
            raise ValueError("profile text must be bounded single-line text")
        return value

    @field_validator("relative_note_path")
    @classmethod
    def validate_note_path(cls, value: str) -> str:
        return validate_conversation_note_relative_path(value)

    @model_validator(mode="after")
    def validate_note_binding(self) -> "DemoTransformation":
        required = (
            self.conversation_id,
            self.expected_message_id,
            self.replacement_message_text,
        )
        if any(value not in self.replacement_note_markdown for value in required):
            raise ValueError("replacement note must preserve its declared binding")
        if self.expected_original_text in self.replacement_note_markdown:
            raise ValueError("replacement note must not retain the replaced message")
        return self


class QuestionReviewedProductDemoProfile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    profile_version: Literal[PROFILE_VERSION]
    source_class: Literal["public-fixture"]
    data_lane: Literal["public"]
    pack_schema: Literal[PACK_SCHEMA]
    transformations: tuple[DemoTransformation, ...]

    @model_validator(mode="after")
    def validate_closed_scope(self) -> "QuestionReviewedProductDemoProfile":
        if len(self.transformations) != 2:
            raise ValueError("profile must target exactly two conversations")
        scoped_nodes = {
            (item.conversation_id, item.node_id) for item in self.transformations
        }
        conversations = {item.conversation_id for item in self.transformations}
        note_paths = {item.relative_note_path for item in self.transformations}
        if len(scoped_nodes) != 2 or len(conversations) != 2 or len(note_paths) != 2:
            raise ValueError("profile targets must be pairwise distinct")
        return self


@dataclass(frozen=True, slots=True)
class MaterializedPublicDemoWorkspace:
    path: Path
    snapshot_tree_hash: str
    materialized_tree_hash: str
    profile_hash: str


@dataclass(frozen=True, slots=True)
class ValidatedParserNoteReference:
    """A validated Parser-owned note target without an absolute-path surface."""

    relative_note_path: str


@dataclass(frozen=True, slots=True)
class PreparedQuestionReviewedDemo:
    workspace: MaterializedPublicDemoWorkspace
    review_directory: Path
    prepared: PreparedReviewRun
    prepare_report: dict[str, object]


@dataclass(frozen=True, slots=True)
class CompletedQuestionReviewedDemo:
    prepared_demo: PreparedQuestionReviewedDemo
    completed_run: CompletedReviewedCoreRun
    pattern_workflow: ReviewedPatternWorkflowResult
    continue_report: dict[str, object]


def _require_safe_demo() -> None:
    if not safe_demo_mode_enabled():
        raise _fail("safe_demo_mode_required")


def validate_public_demo_question(question: str) -> str:
    """Accept only the closed public synthetic question vocabulary."""
    if question not in PUBLIC_SYNTHETIC_DEMO_QUESTIONS:
        raise _fail("synthetic_question_required")
    return question


def validate_materialized_parser_note_reference(
    parser_pack_root: Path,
    relative_note_path: str,
) -> ValidatedParserNoteReference:
    """Resolve a Parser note internally while exposing only its canonical relative path."""
    _require_safe_demo()
    raw_root = Path(parser_pack_root)
    if not raw_root.is_absolute() or ".." in raw_root.parts:
        raise _fail("parser_pack_root_invalid")
    try:
        root_mode = raw_root.lstat().st_mode
    except OSError as error:
        raise _fail("parser_pack_root_unavailable") from error
    if stat.S_ISLNK(root_mode) or not stat.S_ISDIR(root_mode):
        raise _fail("parser_pack_root_unsafe")
    try:
        canonical = validate_conversation_note_relative_path(relative_note_path)
    except ParserPackV14Error as error:
        raise _fail("parser_note_path_invalid") from error

    current = raw_root
    parts = PurePosixPath(canonical).parts
    for index, part in enumerate(parts):
        current = current / part
        try:
            mode = current.lstat().st_mode
        except OSError as error:
            raise _fail("parser_note_target_unavailable") from error
        if stat.S_ISLNK(mode):
            raise _fail("parser_note_symlink_refused")
        if index < len(parts) - 1 and not stat.S_ISDIR(mode):
            raise _fail("parser_note_parent_invalid")
    if not stat.S_ISREG(mode) or current.suffix.lower() != ".md":
        raise _fail("parser_note_target_invalid")
    try:
        resolved_root = raw_root.resolve(strict=True)
        resolved_target = current.resolve(strict=True)
    except OSError as error:
        raise _fail("parser_note_target_unavailable") from error
    if not resolved_target.is_relative_to(resolved_root):
        raise _fail("parser_note_outside_pack")
    return ValidatedParserNoteReference(relative_note_path=canonical)


def _tree_hash(root: Path) -> str:
    records: list[dict[str, str]] = []
    try:
        entries = tuple(sorted(root.rglob("*"), key=lambda item: item.as_posix()))
    except OSError as error:
        raise _fail("workspace_inventory_failed") from error
    for entry in entries:
        if entry.is_symlink():
            raise _fail("workspace_symlink_refused")
        if entry.is_dir():
            continue
        try:
            mode = entry.lstat().st_mode
            content = entry.read_bytes()
        except OSError as error:
            raise _fail("workspace_file_unavailable") from error
        if not stat.S_ISREG(mode):
            raise _fail("workspace_special_file_refused")
        records.append(
            {
                "relative_path": entry.relative_to(root).as_posix(),
                "content_hash": "sha256:" + hashlib.sha256(content).hexdigest(),
            }
        )
    return canonical_hash(records)


def load_public_demo_profile(repository_root: Path) -> QuestionReviewedProductDemoProfile:
    _require_safe_demo()
    root = repository_root.resolve(strict=True)
    path = root / PROFILE_RELATIVE_PATH
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise _fail("profile_invalid") from error
    if not isinstance(raw, dict):
        raise _fail("profile_object_required")
    try:
        return QuestionReviewedProductDemoProfile.model_validate(raw)
    except ValueError as error:
        raise _fail("profile_invalid") from error


def _validate_external_absent_output(output: Path, repository_root: Path) -> Path:
    raw = Path(output)
    if not raw.is_absolute() or ".." in raw.parts:
        raise _fail("workspace_absolute_path_required")
    for candidate in (raw, *raw.parents):
        if candidate.is_symlink():
            raise _fail("workspace_symlink_refused")
    if raw.exists():
        raise _fail("workspace_output_collision")
    try:
        parent = raw.parent.resolve(strict=True)
        repository = repository_root.resolve(strict=True)
    except OSError as error:
        raise _fail("workspace_parent_required") from error
    if not parent.is_dir() or parent == repository or parent.is_relative_to(repository):
        raise _fail("workspace_external_path_required")
    return parent / raw.name


def _read_jsonl(path: Path) -> list[dict[str, object]]:
    try:
        values = [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    except (OSError, json.JSONDecodeError) as error:
        raise _fail("workspace_evidence_invalid") from error
    if any(not isinstance(value, dict) for value in values):
        raise _fail("workspace_evidence_invalid")
    return values


def _write_jsonl(path: Path, values: list[dict[str, object]]) -> None:
    path.write_text(
        "".join(canonical_json(value) + "\n" for value in values),
        encoding="utf-8",
    )


def _validate_and_apply_profile(
    workspace: Path,
    profile: QuestionReviewedProductDemoProfile,
) -> None:
    raw = read_parser_pack_v14(workspace)
    conversations = {item.conversation_id for item in raw.conversations}
    messages = _read_jsonl(workspace / "90_Evidence/messages.jsonl")
    locators = {
        item.conversation_id: item.relative_note_path
        for item in raw.conversation_note_locators
    }
    by_scoped_node = {
        (str(item.get("conversation_id")), str(item.get("node_id"))): item
        for item in messages
    }
    for transformation in profile.transformations:
        if transformation.conversation_id not in conversations:
            raise _fail("profile_conversation_mismatch")
        record = by_scoped_node.get(
            (transformation.conversation_id, transformation.node_id)
        )
        if (
            record is None
            or record.get("message_id") != transformation.expected_message_id
            or record.get("text") != transformation.expected_original_text
        ):
            raise _fail("profile_message_mismatch")
        if locators.get(transformation.conversation_id) != transformation.relative_note_path:
            raise _fail("profile_locator_mismatch")
        note = workspace / transformation.relative_note_path
        try:
            original_note = note.read_text(encoding="utf-8")
        except OSError as error:
            raise _fail("profile_note_unavailable") from error
        if (
            transformation.expected_original_text not in original_note
            or transformation.expected_message_id not in original_note
            or transformation.conversation_id not in original_note
        ):
            raise _fail("profile_note_mismatch")
        record["text"] = transformation.replacement_message_text
        note.write_text(transformation.replacement_note_markdown, encoding="utf-8")
    _write_jsonl(workspace / "90_Evidence/messages.jsonl", messages)
    verified = read_parser_pack_v14(workspace)
    verified_messages = {
        (item.conversation_id, item.node_id): item for item in verified.messages
    }
    for transformation in profile.transformations:
        message = verified_messages[(transformation.conversation_id, transformation.node_id)]
        note = (workspace / transformation.relative_note_path).read_text(encoding="utf-8")
        if (
            message.text != transformation.replacement_message_text
            or transformation.replacement_message_text not in note
            or transformation.expected_message_id not in note
        ):
            raise _fail("materialized_pack_binding_mismatch")


def materialize_public_demo_workspace(
    *,
    output_directory: Path,
    repository_root: Path,
) -> MaterializedPublicDemoWorkspace:
    """Atomically publish one deterministic external public-fixture workspace."""
    _require_safe_demo()
    root = repository_root.resolve(strict=True)
    source = root / SNAPSHOT_RELATIVE_PATH
    if source.is_symlink() or not source.is_dir():
        raise _fail("official_snapshot_unavailable")
    try:
        read_parser_pack_v14(source)
    except ParserPackV14Error as error:
        raise _fail("official_snapshot_invalid") from error
    snapshot_tree_hash = _tree_hash(source)
    profile = load_public_demo_profile(root)
    profile_hash = canonical_hash(profile.model_dump(mode="json"))
    output = _validate_external_absent_output(output_directory, root)
    temporary = Path(tempfile.mkdtemp(prefix=f".{output.name}.tmp-", dir=output.parent))
    published = False
    try:
        shutil.copytree(source, temporary, dirs_exist_ok=True, symlinks=False)
        _validate_and_apply_profile(temporary, profile)
        materialized_tree_hash = _tree_hash(temporary)
        if _tree_hash(source) != snapshot_tree_hash:
            raise _fail("official_snapshot_changed")
        try:
            _rename_directory_noreplace(temporary, output)
        except PublicReviewedCoreSliceError as error:
            raise _fail("workspace_publication_failed") from error
        published = True
    except QuestionReviewedProductDemoError:
        raise
    except (OSError, ParserPackV14Error) as error:
        raise _fail("workspace_materialization_failed") from error
    finally:
        if not published and temporary.exists() and not temporary.is_symlink():
            shutil.rmtree(temporary, ignore_errors=True)
    return MaterializedPublicDemoWorkspace(
        path=output,
        snapshot_tree_hash=snapshot_tree_hash,
        materialized_tree_hash=materialized_tree_hash,
        profile_hash=profile_hash,
    )


def assert_materialized_workspace_unchanged(
    workspace: MaterializedPublicDemoWorkspace,
) -> None:
    if _tree_hash(workspace.path) != workspace.materialized_tree_hash:
        raise _fail("materialized_workspace_changed")


def prepare_question_reviewed_demo(
    *,
    workspace_directory: Path,
    review_directory: Path,
    question: str,
    repository_root: Path,
    top_k: int = 2,
) -> PreparedQuestionReviewedDemo:
    _require_safe_demo()
    validated_question = validate_public_demo_question(question)
    workspace = materialize_public_demo_workspace(
        output_directory=workspace_directory,
        repository_root=repository_root,
    )
    # Both final paths are caller-visible publication boundaries.  A later
    # writer may have created, replaced, or mutated either path, so this
    # orchestration layer never removes them after downstream failure.
    report = prepare_reviewed_core_run(
        input_directory=workspace.path,
        output_directory=review_directory,
        question=validated_question,
        top_k=top_k,
        repository_root=repository_root,
    )
    assert_materialized_workspace_unchanged(workspace)
    prepared = _load_prepared_run(Path(review_directory).resolve(strict=True))
    return PreparedQuestionReviewedDemo(
        workspace=workspace,
        review_directory=Path(review_directory).resolve(strict=True),
        prepared=prepared,
        prepare_report=report,
    )


def record_question_review_event(
    demo: PreparedQuestionReviewedDemo,
    *,
    candidate_id: str,
    action: str,
    recorded_at: str,
    repository_root: Path,
    classification: str | None = None,
    human_rationale: str | None = None,
) -> PreparedQuestionReviewedDemo:
    _require_safe_demo()
    assert_materialized_workspace_unchanged(demo.workspace)
    record_review_event(
        run_directory=demo.review_directory,
        candidate_id=candidate_id,
        action=action,
        classification=classification,
        recorded_at=recorded_at,
        human_rationale=human_rationale,
        repository_root=repository_root,
    )
    assert_materialized_workspace_unchanged(demo.workspace)
    return replace(demo, prepared=_load_prepared_run(demo.review_directory))


def continue_question_reviewed_demo(
    demo: PreparedQuestionReviewedDemo,
    *,
    approved_for_local_analysis: bool,
    approved_at: str,
    segmentation_version: str,
    repository_root: Path,
) -> CompletedQuestionReviewedDemo:
    _require_safe_demo()
    assert_materialized_workspace_unchanged(demo.workspace)
    report = continue_reviewed_core_run(
        input_directory=demo.workspace.path,
        run_directory=demo.review_directory,
        approved_for_local_analysis=approved_for_local_analysis,
        approved_at=approved_at,
        segmentation_version=segmentation_version,
        repository_root=repository_root,
    )
    assert_materialized_workspace_unchanged(demo.workspace)
    completed = load_completed_reviewed_core_run(
        demo.review_directory,
        repository_root=repository_root,
    )
    pattern_workflow = derive_reviewed_pattern_workflow(
        completed,
        repository_root=repository_root,
    )
    return CompletedQuestionReviewedDemo(
        prepared_demo=replace(demo, prepared=completed.prepared),
        completed_run=completed,
        pattern_workflow=pattern_workflow,
        continue_report=report,
    )
