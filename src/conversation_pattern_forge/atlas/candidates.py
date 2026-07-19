"""ConversationCandidate derivation from guided synthetic signals."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from conversation_pattern_forge.atlas.index import SyntheticConversation
from conversation_pattern_forge.atlas.question import QUESTION_SCORER_VERSION, score_question_relevance
from conversation_pattern_forge.atlas.scoring import SCORER_VERSION, score_signals
from conversation_pattern_forge.atlas.signals import SIGNAL_EXTRACTOR_VERSION, ExtractedSignals, extract_signals
from conversation_pattern_forge.corpus.models import CorpusConversation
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
    corpus_conversation_id: str | None = None
    identity_kind: str | None = None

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
        if self.corpus_conversation_id is not None:
            value["corpus_conversation_id"] = self.corpus_conversation_id
            value["identity_kind"] = self.identity_kind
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


def derive_question_driven_candidate(
    conversation: CorpusConversation,
    weights: dict[str, float],
    *,
    question_terms: tuple[str, ...],
    scan_spec_hash: str,
) -> ConversationCandidate:
    """Combine workflow evidence and question relevance without conflating them."""
    signals = extract_signals(conversation, theme_terms=frozenset(question_terms))
    workflow_score = score_signals(signals, weights)
    question_score = score_question_relevance(conversation, question_terms)
    score = round(workflow_score.score + question_score.score, 6)
    reasons_list = list(workflow_score.reasons + (question_score.reason,))
    refs = tuple(
        sorted(
            set(
                signals.human_intent_refs
                + signals.expected_result_refs
                + signals.artifact_refs
                + signals.tool_refs
                + signals.assistant_corroboration_refs
                + signals.theme_refs
                + question_score.evidence_refs
                + tuple(ref for refs in signals.work_gestures.values() for ref in refs)
            )
        )
    )
    if not refs and conversation.messages:
        fallback = conversation.messages[0].evidence_ref
        refs = (fallback,)
        reasons_list.append(f"scan_scope_evidence|evidence={fallback}|score=0.000")
    reasons = tuple(sorted(reasons_list))
    identity_seed = {
        "conversation": conversation.to_dict(),
        "scan_spec_hash": scan_spec_hash,
        "signal_extractor": SIGNAL_EXTRACTOR_VERSION,
        "workflow_scorer": SCORER_VERSION,
        "question_scorer": QUESTION_SCORER_VERSION,
    }
    candidate_id = f"candidate-{canonical_hash(identity_seed).removeprefix('sha256:')[:16]}"
    explicit_corpus_identity = conversation.source_identity is not None
    base = {
        "candidate_id": candidate_id,
        "pseudonymous_conversation_id": conversation.conversation_id,
        "score": score,
        "signals": signals.to_dict(),
        "reasons": list(reasons),
        "evidence_refs": list(refs),
        "context_status": "explicit" if signals.human_intent_refs else "observed",
        "versions": {
            "signal_extractor": SIGNAL_EXTRACTOR_VERSION,
            "workflow_scorer": SCORER_VERSION,
            "question_scorer": QUESTION_SCORER_VERSION,
        },
        "scan_spec_hash": scan_spec_hash,
        "workflow_score": workflow_score.score,
        "question_score": question_score.score,
    }
    if explicit_corpus_identity:
        base.update(
            {
                "corpus_conversation_id": conversation.conversation_id,
                "identity_kind": "corpus_identity_not_pseudonymous",
            }
        )
    return ConversationCandidate(
        candidate_id=candidate_id,
        pseudonymous_conversation_id=conversation.conversation_id,
        score=score,
        signals=signals,
        reasons=reasons,
        evidence_refs=refs,
        context_status=base["context_status"],
        candidate_hash=canonical_hash(base),
        corpus_conversation_id=(
            conversation.conversation_id if explicit_corpus_identity else None
        ),
        identity_kind=(
            "corpus_identity_not_pseudonymous" if explicit_corpus_identity else None
        ),
    )


def derive_question_driven_candidates(
    conversations: tuple[CorpusConversation, ...],
    weights: dict[str, float],
    *,
    question_terms: tuple[str, ...],
    scan_spec_hash: str,
) -> tuple[ConversationCandidate, ...]:
    return tuple(
        sorted(
            (
                derive_question_driven_candidate(
                    conversation,
                    weights,
                    question_terms=question_terms,
                    scan_spec_hash=scan_spec_hash,
                )
                for conversation in conversations
            ),
            key=lambda candidate: (-candidate.score, candidate.pseudonymous_conversation_id),
        )
    )


def derive_corpus_wide_candidate(
    conversation: CorpusConversation,
    weights: dict[str, float],
    *,
    scan_spec_hash: str,
) -> ConversationCandidate:
    """Derive diagnostic Atlas evidence without a question or filtering gate."""
    signals = extract_signals(conversation)
    scored = score_signals(signals, weights)
    refs = tuple(
        sorted(
            set(
                signals.human_intent_refs
                + signals.expected_result_refs
                + signals.artifact_refs
                + signals.tool_refs
                + signals.assistant_corroboration_refs
                + signals.theme_refs
                + tuple(ref for values in signals.work_gestures.values() for ref in values)
            )
        )
    )
    if not refs and conversation.messages:
        refs = (conversation.messages[0].evidence_ref,)
    identity_seed = {
        "conversation": conversation.to_dict(),
        "scan_spec_hash": scan_spec_hash,
        "discovery_mode": "corpus_wide",
        "signal_extractor": SIGNAL_EXTRACTOR_VERSION,
        "workflow_scorer": SCORER_VERSION,
    }
    candidate_id = f"candidate-{canonical_hash(identity_seed).removeprefix('sha256:')[:16]}"
    base = {
        "candidate_id": candidate_id,
        "pseudonymous_conversation_id": conversation.conversation_id,
        "score": scored.score,
        "signals": signals.to_dict(),
        "reasons": list(scored.reasons),
        "evidence_refs": list(refs),
        "context_status": "explicit" if signals.human_intent_refs else "observed",
        "versions": {
            "signal_extractor": SIGNAL_EXTRACTOR_VERSION,
            "workflow_scorer": SCORER_VERSION,
        },
        "scan_spec_hash": scan_spec_hash,
        "discovery_mode": "corpus_wide",
        "corpus_conversation_id": conversation.conversation_id,
        "identity_kind": "corpus_identity_not_pseudonymous",
    }
    return ConversationCandidate(
        candidate_id=candidate_id,
        pseudonymous_conversation_id=conversation.conversation_id,
        score=scored.score,
        signals=signals,
        reasons=scored.reasons,
        evidence_refs=refs,
        context_status=base["context_status"],
        candidate_hash=canonical_hash(base),
        corpus_conversation_id=conversation.conversation_id,
        identity_kind="corpus_identity_not_pseudonymous",
    )


def derive_corpus_wide_candidates(
    conversations: tuple[CorpusConversation, ...],
    weights: dict[str, float],
    *,
    scan_spec_hash: str,
) -> tuple[ConversationCandidate, ...]:
    """Rank every conversation diagnostically; callers must not use rank as scope."""
    return tuple(
        sorted(
            (
                derive_corpus_wide_candidate(
                    conversation,
                    weights,
                    scan_spec_hash=scan_spec_hash,
                )
                for conversation in conversations
            ),
            key=lambda candidate: (-candidate.score, candidate.pseudonymous_conversation_id),
        )
    )
