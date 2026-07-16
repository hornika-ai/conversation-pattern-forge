from conversation_pattern_forge.atlas.candidates import derive_candidate
from conversation_pattern_forge.atlas.index import CorpusMessage, SyntheticConversation
from conversation_pattern_forge.atlas.signals import ASSISTANT_ONLY_HUMAN_INTENT_ALLOWED, extract_signals


WEIGHTS = {
    "user_goal_constraint_correction_refusal_decision": 3.0,
    "user_expected_result": 2.0,
    "explicit_work_gesture": 2.0,
    "observed_file_artifact_tool_or_model": 1.0,
    "assistant_corroborating_step_or_result": 1.0,
    "isolated_theme_mention": 0.5,
}


def conversation(*messages: CorpusMessage) -> SyntheticConversation:
    return SyntheticConversation("syn-conv-test", "1.0.0", "synthetic", messages)


def test_assistant_text_cannot_create_human_intent_alone():
    assert ASSISTANT_ONLY_HUMAN_INTENT_ALLOWED is False
    item = conversation(
        CorpusMessage("u1", "user", "Video workflow."),
        CorpusMessage("a1", "assistant", "Create a plan, configure the tool, inspect the result, and deliver it."),
    )
    signals = extract_signals(item)

    assert signals.human_intent_refs == ()
    assert signals.assistant_corroboration_refs == ("syn-conv-test/a1",)
    assert signals.workflow_signal is False


def test_human_intent_is_derived_from_user_message_refs_only():
    item = conversation(
        CorpusMessage("u1", "user", "Create a video plan and compare prompt options."),
        CorpusMessage("a1", "assistant", "I will create and compare them."),
    )
    signals = extract_signals(item)

    assert signals.human_intent_refs == ("syn-conv-test/u1",)
    assert signals.workflow_signal is True


def test_isolated_keyword_never_becomes_a_workflow_signal():
    item = conversation(CorpusMessage("u1", "user", "Workflow."))
    candidate = derive_candidate(item, WEIGHTS)

    assert candidate.signals.human_intent_refs == ()
    assert candidate.signals.workflow_signal is False
    assert candidate.score == 0.5
    assert candidate.reasons == (
        "isolated_theme_mention|weight=0.500|evidence=syn-conv-test/u1",
    )
