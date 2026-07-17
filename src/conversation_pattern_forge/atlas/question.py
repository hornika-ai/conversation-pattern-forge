"""Deterministic compilation and scoring of human discovery questions."""

from __future__ import annotations

from dataclasses import dataclass

from conversation_pattern_forge.atlas.index import tokenize
from conversation_pattern_forge.corpus.models import CorpusConversation


QUESTION_COMPILER_VERSION = "question-compiler/1.0.0"
QUESTION_SCORER_VERSION = "question-relevance/1.0.0"
QUESTION_TERM_WEIGHT = 1.25
STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "conversation",
        "conversations",
        "for",
        "in",
        "of",
        "or",
        "the",
        "to",
        "which",
        "with",
    }
)


@dataclass(frozen=True, slots=True)
class QuestionRelevance:
    score: float
    matched_terms: tuple[str, ...]
    evidence_refs: tuple[str, ...]
    reason: str


def compile_question_terms(question: str) -> tuple[str, ...]:
    terms = tuple(sorted({term for term in tokenize(question) if term not in STOP_WORDS}))
    if not terms:
        raise ValueError("the discovery question must contain at least one searchable term")
    return terms


def score_question_relevance(
    conversation: CorpusConversation,
    question_terms: tuple[str, ...],
) -> QuestionRelevance:
    matched_terms: set[str] = set()
    refs: set[str] = set()
    wanted = frozenset(question_terms)
    for message in conversation.messages:
        if message.role != "user":
            continue
        overlap = wanted.intersection(tokenize(message.content))
        if overlap:
            matched_terms.update(overlap)
            refs.add(message.evidence_ref)
    score = round(len(matched_terms) * QUESTION_TERM_WEIGHT, 6)
    reason = (
        "question_relevance"
        f"|weight_per_term={QUESTION_TERM_WEIGHT:.3f}"
        f"|matched_terms={','.join(sorted(matched_terms)) or 'none'}"
        f"|evidence={','.join(sorted(refs)) or 'none'}"
    )
    return QuestionRelevance(
        score=score,
        matched_terms=tuple(sorted(matched_terms)),
        evidence_refs=tuple(sorted(refs)),
        reason=reason,
    )
