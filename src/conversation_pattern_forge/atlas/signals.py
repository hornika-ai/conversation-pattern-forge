"""Deterministic guided signal extraction with explicit user-intent provenance."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from conversation_pattern_forge.atlas.index import SyntheticConversation, tokenize
from conversation_pattern_forge.corpus.models import CorpusConversation, CorpusMessage


CONFIG_SOURCE = "configs/atlas_taxonomy.v1.json"
ASSISTANT_ONLY_HUMAN_INTENT_ALLOWED = False
SIGNAL_EXTRACTOR_VERSION = "guided-signals/1.0.0"

INTENT_VERBS = frozenset(
    {"build", "compare", "create", "deliver", "draft", "generate", "make", "plan", "preserve", "rename", "select", "turn"}
)
EXPECTED_RESULT_MARKERS = frozenset({"deliverable", "output", "packet", "plan", "result", "sequence"})
THEME_TERMS = frozenset({"animation", "media", "motion", "shot", "video", "workflow"})
ARTIFACT_TERMS = frozenset({"file", "keyframe", "packet", "prompt", "reference", "result", "shot"})
TOOL_TERMS = frozenset({"generator", "renderer", "tool"})
WORK_GESTURE_TERMS = {
    "frame_intent": frozenset({"build", "create", "make", "plan", "turn"}),
    "specify_constraints": frozenset({"constraint", "continuity", "keep", "must", "preserve", "same"}),
    "collect_reference": frozenset({"reference"}),
    "compare_options": frozenset({"compare", "options", "variants"}),
    "draft_instruction": frozenset({"draft", "instruction", "prompt"}),
    "configure_tool": frozenset({"configure", "duration", "settings"}),
    "execute_or_generate": frozenset({"execute", "generate", "render"}),
    "inspect_result": frozenset({"inspect", "review", "result"}),
    "revise": frozenset({"adjust", "correct", "fix", "revise"}),
    "select": frozenset({"choose", "select"}),
    "package_or_deliver": frozenset({"deliver", "package", "packet"}),
}


@dataclass(frozen=True, slots=True)
class ExtractedSignals:
    human_intent_refs: tuple[str, ...]
    expected_result_refs: tuple[str, ...]
    work_gestures: dict[str, tuple[str, ...]]
    artifact_refs: tuple[str, ...]
    tool_refs: tuple[str, ...]
    assistant_corroboration_refs: tuple[str, ...]
    theme_refs: tuple[str, ...]
    unmapped_refs: tuple[str, ...]
    workflow_signal: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "human_intent_refs": list(self.human_intent_refs),
            "expected_result_refs": list(self.expected_result_refs),
            "work_gestures": {key: list(value) for key, value in sorted(self.work_gestures.items())},
            "artifact_refs": list(self.artifact_refs),
            "tool_refs": list(self.tool_refs),
            "assistant_corroboration_refs": list(self.assistant_corroboration_refs),
            "theme_refs": list(self.theme_refs),
            "unmapped_refs": list(self.unmapped_refs),
            "workflow_signal": self.workflow_signal,
            "extractor_version": SIGNAL_EXTRACTOR_VERSION,
        }


def _ref(
    conversation: SyntheticConversation | CorpusConversation,
    message: object,
) -> str:
    if isinstance(message, CorpusMessage):
        return message.evidence_ref
    return f"{conversation.conversation_id}/{getattr(message, 'message_ref')}"


def extract_signals(
    conversation: SyntheticConversation | CorpusConversation,
    *,
    theme_terms: frozenset[str] | None = None,
) -> ExtractedSignals:
    intent_refs: list[str] = []
    expected_refs: list[str] = []
    gesture_refs: dict[str, list[str]] = {}
    artifact_refs: list[str] = []
    tool_refs: list[str] = []
    assistant_refs: list[str] = []
    theme_refs: list[str] = []

    effective_theme_terms = THEME_TERMS if theme_terms is None else theme_terms
    for message in conversation.messages:
        words = frozenset(tokenize(message.text))
        evidence_ref = _ref(conversation, message)
        if words & effective_theme_terms:
            theme_refs.append(evidence_ref)
        if message.role == "assistant":
            if any(words & terms for terms in WORK_GESTURE_TERMS.values()):
                assistant_refs.append(evidence_ref)
            continue
        if message.role != "user":
            # Parser V1.4 roles are intentionally open. Only the exact source
            # role ``user`` is evidence of human intent.
            continue
        if words & INTENT_VERBS:
            intent_refs.append(evidence_ref)
        if words & EXPECTED_RESULT_MARKERS:
            expected_refs.append(evidence_ref)
        if words & ARTIFACT_TERMS:
            artifact_refs.append(evidence_ref)
        if words & TOOL_TERMS:
            tool_refs.append(evidence_ref)
        for gesture, terms in WORK_GESTURE_TERMS.items():
            if words & terms:
                gesture_refs.setdefault(gesture, []).append(evidence_ref)

    normalized_gestures = {key: tuple(sorted(set(value))) for key, value in gesture_refs.items()}
    unique_intent_refs = tuple(sorted(set(intent_refs)))
    unmapped_refs = unique_intent_refs if unique_intent_refs and not normalized_gestures else ()
    if unmapped_refs:
        normalized_gestures["unmapped"] = unmapped_refs
    guided_gesture_count = len(set(normalized_gestures) - {"unmapped"})
    workflow_signal = bool(unique_intent_refs and guided_gesture_count >= 2)
    return ExtractedSignals(
        human_intent_refs=unique_intent_refs,
        expected_result_refs=tuple(sorted(set(expected_refs))),
        work_gestures=normalized_gestures,
        artifact_refs=tuple(sorted(set(artifact_refs))),
        tool_refs=tuple(sorted(set(tool_refs))),
        assistant_corroboration_refs=tuple(sorted(set(assistant_refs))),
        theme_refs=tuple(sorted(set(theme_refs))),
        unmapped_refs=unmapped_refs,
        workflow_signal=workflow_signal,
    )
