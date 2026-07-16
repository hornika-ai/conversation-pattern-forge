from conversation_pattern_forge.action_preview.kling_sequence_builder import INSTALLATION_ALLOWED, LABEL


def test_action_preview_is_labelled_and_never_installs():
    assert LABEL == "preview"
    assert INSTALLATION_ALLOWED is False
