import json
from pathlib import Path

from conversation_pattern_forge.atlas.candidates import derive_candidates
from conversation_pattern_forge.atlas.index import CorpusMessage, SyntheticConversation


ROOT = Path(__file__).resolve().parents[2]


def test_user_intent_weight_exceeds_assistant_corroboration():
    weights = json.loads((ROOT / "configs/scan_weights.v1.json").read_text())["weights"]
    assert weights["user_goal_constraint_correction_refusal_decision"] > weights["assistant_corroborating_step_or_result"]
    assert weights["isolated_theme_mention"] < weights["explicit_work_gesture"]


def test_equal_scores_use_conversation_id_ascending_tie_breaker():
    weights = json.loads((ROOT / "configs/scan_weights.v1.json").read_text())["weights"]
    conversations = tuple(
        SyntheticConversation(
            conversation_id,
            "1.0.0",
            "synthetic",
            (CorpusMessage("u1", "user", "Create a video plan and compare options."),),
        )
        for conversation_id in ("syn-conv-b", "syn-conv-a")
    )

    candidates = derive_candidates(conversations, weights)

    assert candidates[0].score == candidates[1].score
    assert [candidate.pseudonymous_conversation_id for candidate in candidates] == [
        "syn-conv-a",
        "syn-conv-b",
    ]
