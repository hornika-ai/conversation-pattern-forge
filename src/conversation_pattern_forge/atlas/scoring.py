"""Inspectable deterministic scoring for ConversationCandidate objects."""

from __future__ import annotations

from dataclasses import dataclass

from conversation_pattern_forge.atlas.signals import ExtractedSignals


CONFIG_SOURCE = "configs/scan_weights.v1.json"
COMPONENT_STATUS = "implemented_first_milestone"
SCORER_VERSION = "candidate-scorer/1.0.0"


@dataclass(frozen=True, slots=True)
class ScoreResult:
    score: float
    reasons: tuple[str, ...]


def score_signals(signals: ExtractedSignals, weights: dict[str, float]) -> ScoreResult:
    contributions: list[tuple[str, float, tuple[str, ...]]] = []
    if signals.human_intent_refs:
        contributions.append(
            ("user_goal_constraint_correction_refusal_decision", weights["user_goal_constraint_correction_refusal_decision"], signals.human_intent_refs)
        )
    if signals.expected_result_refs:
        contributions.append(("user_expected_result", weights["user_expected_result"], signals.expected_result_refs))
    guided_gestures = tuple(sorted(set(signals.work_gestures) - {"unmapped"}))
    for gesture in guided_gestures:
        contributions.append((f"explicit_work_gesture:{gesture}", weights["explicit_work_gesture"], signals.work_gestures[gesture]))
    observed_refs = tuple(sorted(set(signals.artifact_refs + signals.tool_refs)))
    if observed_refs:
        contributions.append(
            ("observed_file_artifact_tool_or_model", weights["observed_file_artifact_tool_or_model"], observed_refs)
        )
    if signals.assistant_corroboration_refs:
        contributions.append(
            ("assistant_corroborating_step_or_result", weights["assistant_corroborating_step_or_result"], signals.assistant_corroboration_refs)
        )
    if signals.theme_refs and not signals.human_intent_refs:
        contributions.append(("isolated_theme_mention", weights["isolated_theme_mention"], signals.theme_refs))

    score = round(sum(value for _, value, _ in contributions), 6)
    reasons = tuple(
        f"{name}|weight={value:.3f}|evidence={','.join(refs)}"
        for name, value, refs in sorted(contributions, key=lambda item: item[0])
    )
    return ScoreResult(score=score, reasons=reasons)
