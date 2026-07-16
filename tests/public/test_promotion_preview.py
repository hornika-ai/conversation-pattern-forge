import pytest

from conversation_pattern_forge.promotion.target_projection import ExternalWriteForbidden, assert_preview_only


def test_promotion_is_preview_only():
    assert_preview_only("preview_only")
    with pytest.raises(ExternalWriteForbidden):
        assert_preview_only("write")
