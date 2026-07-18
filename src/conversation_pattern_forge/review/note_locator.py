"""Fail-closed consumer boundary for Parser-owned conversation note locations."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import MappingProxyType

from conversation_pattern_forge.adapters.parser_pack_v14 import (
    ParserPackV14Raw,
    validate_conversation_note_relative_path,
)
from conversation_pattern_forge.atlas.candidates import ConversationCandidate
from conversation_pattern_forge.corpus.models import CorpusPack


LOCATOR_CONTRACT_STATUS = "producer_relation_available"
LOCATOR_VERSION = "parser-conversation-note-locator/1.0.0"


class ParserNoteLocationError(LookupError):
    """Raised when an explicit Parser-owned location cannot be resolved safely."""


def validate_relative_markdown_path(value: str) -> str:
    return validate_conversation_note_relative_path(value)


class ParserConversationNoteLocator:
    """Resolve only an explicit producer-supplied relation; never infer filenames."""

    __slots__ = ("_locations",)

    def __init__(self, raw_pack: ParserPackV14Raw) -> None:
        descriptor = raw_pack.conversation_note_locator
        if descriptor.state != "emitted":
            raise ParserNoteLocationError(
                "parser_note_locator:not_emitted:producer did not emit note locations"
            )
        normalized = {
            item.conversation_id: validate_relative_markdown_path(
                item.relative_note_path
            )
            for item in raw_pack.conversation_note_locators
        }
        if not normalized:
            raise ParserNoteLocationError(
                "parser_note_locator:empty:producer relation contains no records"
            )
        self._locations = MappingProxyType(normalized)

    def resolve(self, source_conversation_id: str) -> str:
        try:
            return self._locations[source_conversation_id]
        except KeyError as error:
            raise ParserNoteLocationError(
                "parser_note_locator:unknown_conversation:no note location for candidate"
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
