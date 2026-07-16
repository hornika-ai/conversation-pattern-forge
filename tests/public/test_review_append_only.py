from conversation_pattern_forge.review.decision_log import append_decision


def test_review_decisions_are_append_only():
    first = ({"review_id": "review-1", "decision": "approve"},)
    updated = append_decision(first, {"review_id": "review-2", "decision": "reclassify"})
    assert len(first) == 1
    assert len(updated) == 2
    assert updated[0] == first[0]
