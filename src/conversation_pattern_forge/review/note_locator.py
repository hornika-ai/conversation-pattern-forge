"""Fail-closed consumer boundary for Parser-owned conversation note locations."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Mapping

from conversation_pattern_forge.atlas.candidates import ConversationCandidate
from conversation_pattern_forge.corpus.models import CorpusPack


LOCATOR_CONTRACT_STATUS = "upstream_relation_required"
UPSTREAM_CONTRACT_GAP = (
    "openai-obsidian-pack-v1.4 does not publish a conversation_id-to-relative-note-path relation"
)


class ParserNoteLocationError(LookupError):
    """Raised when an explicit Parser-owned location cannot be resolved safely."""


def validate_relative_markdown_path(value: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or "\\" in value
        or ":" in value
        or any(ord(character) < 32 for character in value)
        or any(character in value for character in "[]|#")
    ):
        raise ValueError("Parser note location must be a controlled POSIX relative path")
    raw_parts = value.split("/")
    if any(part in ("", ".", "..") for part in raw_parts):
        raise ValueError("Parser note location must not traverse or normalize directories")
    path = PurePosixPath(value)
    if path.is_absolute():
        raise ValueError("Parser note location must not be absolute or traverse directories")
    if not path.parts or path.parts[0] != "10_Conversations":
        raise ValueError("Parser note location must remain under 10_Conversations")
    if path.suffix.lower() != ".md":
        raise ValueError("Parser note location must identify a Markdown note")
    return path.as_posix()


class ParserConversationNoteLocator:
    """Resolve only an explicit producer-supplied relation; never infer filenames."""

    __slots__ = ("_locations",)

    def __init__(self, locations: Mapping[str, str]) -> None:
        if not locations:
            raise ValueError("Parser note locator requires an explicit relation")
        normalized: dict[str, str] = {}
        for source_conversation_id, relative_path in locations.items():
            if not isinstance(source_conversation_id, str) or not source_conversation_id:
                raise ValueError("Parser note locator source identity must be non-empty")
            normalized[source_conversation_id] = validate_relative_markdown_path(relative_path)
        if len(set(normalized.values())) != len(normalized):
            raise ValueError("Parser note locator paths must be unique")
        self._locations = MappingProxyType(normalized)

    def resolve(self, source_conversation_id: str) -> str:
        try:
            return self._locations[source_conversation_id]
        except KeyError as error:
            raise ParserNoteLocationError(
                "Parser-owned conversation note relation is missing for this candidate"
            ) from error

    def resolve_existing(self, source_conversation_id: str, *, pack_root: Path) -> str:
        relative_path = self.resolve(source_conversation_id)
        root = pack_root.resolve(strict=True)
        if pack_root.is_symlink():
            raise ParserNoteLocationError("Parser pack root must not be a symlink")
        candidate = root.joinpath(*PurePosixPath(relative_path).parts)
        current = root
        for part in PurePosixPath(relative_path).parts:
            current = current / part
            if current.is_symlink():
                raise ParserNoteLocationError("Parser note location must not cross a symlink")
        if not candidate.is_file():
            raise ParserNoteLocationError("Parser-owned conversation note does not exist")
        return relative_path


@dataclass(frozen=True, slots=True)
class CandidateNoteLink:
    candidate_id: str
    relative_note_path: str

    def __post_init__(self) -> None:
        if not self.candidate_id:
            raise ValueError("candidate note link requires a candidate identity")
        validate_relative_markdown_path(self.relative_note_path)

    def to_dict(self) -> dict[str, str]:
        return {
            "candidate_id": self.candidate_id,
            "relative_note_path": self.relative_note_path,
        }


def resolve_candidate_note(
    candidate: ConversationCandidate,
    pack: CorpusPack,
    locator: ParserConversationNoteLocator,
    *,
    pack_root: Path,
) -> CandidateNoteLink:
    """Use reader-internal source identity without serializing the identity relation."""
    corpus_id = candidate.corpus_conversation_id or candidate.pseudonymous_conversation_id
    matches = [item for item in pack.conversations if item.conversation_id == corpus_id]
    if len(matches) != 1 or matches[0].source_identity is None:
        raise ParserNoteLocationError(
            "candidate does not resolve to one Parser source conversation identity"
        )
    path = locator.resolve_existing(
        matches[0].source_identity.conversation_id,
        pack_root=pack_root,
    )
    return CandidateNoteLink(candidate_id=candidate.candidate_id, relative_note_path=path)
