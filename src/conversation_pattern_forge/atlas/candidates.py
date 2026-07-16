"""ConversationCandidate derivation from guided synthetic signals."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from conversation_pattern_forge.atlas.index import SyntheticConversation
from conversation_pattern_forge.atlas.scoring import SCORER_VERSION, score_signals
from conversation_pattern_forge.atlas.signals import SIGNAL_EXTRACTOR_VERSION, ExtractedSignals, extract_signals
from conversation_pattern_forge.serialization import canonical_hash


CANDIDATE_SCHEMA = "schemas/conversation_candidate.schema.json"
COMPONENT_STATUS = "implemented_first_milestone"


@dataclass(frozen=True, slots=True)
class ConversationCandidate:
    candidate_id: str
    pseudonymous_conversation_id: str
    score: float
    signals: ExtractedSignals
    reasons: tuple[str, ...]
    evidence_refs: tuple[str, ...]
    context_status: str
    candidate_hash: str

    def to_dict(self, *, include_hash: bool = True) -> dict[str, Any]:
        value = {
            "candidate_id": self.candidate_id,
            "pseudonymous_conversation_id": self.pseudonymous_conversation_id,
            "score": self.score,
            "signals": self.signals.to_dict(),
            "reasons": list(self.reasons),
            "evidence_refs": list(self.evidence_refs),
            "context_status": self.context_status,
        }
        if include_hash:
            value["candidate_hash"] = self.candidate_hash
        return value


def derive_candidate(conversation: SyntheticConversation, weights: dict[str, float]) -> ConversationCandidate:
    signals = extract_signals(conversation)
    score = score_signals(signals, weights)
    refs = tuple(
        sorted(
            set(
                signals.human_intent_refs
                + signals.expected_result_refs
                + signals.artifact_refs
                + signals.tool_refs
                + signals.assistant_corroboration_refs
                + signals.theme_refs
                + tuple(ref for refs in signals.work_gestures.values() for ref in refs)
            )
        )
    )
    candidate_id = f"candidate-{conversation.conversation_id}"
    base = {
        "candidate_id": candidate_id,
        "pseudonymous_conversation_id": conversation.conversation_id,
        "score": score.score,
        "signals": signals.to_dict(),
        "reasons": list(score.reasons),
        "evidence_refs": list(refs),
        "context_status": "explicit" if signals.human_intent_refs else "observed",
        "versions": {"signal_extractor": SIGNAL_EXTRACTOR_VERSION, "scorer": SCORER_VERSION},
    }
    return ConversationCandidate(
        candidate_id=candidate_id,
        pseudonymous_conversation_id=conversation.conversation_id,
        score=score.score,
        signals=signals,
        reasons=score.reasons,
        evidence_refs=refs,
        context_status=base["context_status"],
        candidate_hash=canonical_hash(base),
    )


def derive_candidates(
    conversations: tuple[SyntheticConversation, ...], weights: dict[str, float]
) -> tuple[ConversationCandidate, ...]:
    return tuple(
        sorted(
            (derive_candidate(conversation, weights) for conversation in conversations),
            key=lambda candidate: (-candidate.score, candidate.pseudonymous_conversation_id),
        )
    )
