from conversation_pattern_forge.discovery.corpus_approval import APPROVAL_DIMENSIONS


def test_publication_and_model_processing_are_separate_permissions():
    assert "approved_for_model_processing" in APPROVAL_DIMENSIONS
    assert "approved_for_public_demo" in APPROVAL_DIMENSIONS
    assert "approved_for_repository" in APPROVAL_DIMENSIONS
    assert len(set(APPROVAL_DIMENSIONS)) == 4
