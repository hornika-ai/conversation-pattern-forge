from conversation_pattern_forge.policy import reclassification_invalidates_candidates, route_permissions


def test_workflow_route_allows_workflow_but_skill_needs_separate_gates():
    initial = route_permissions("workflow")
    assert initial.workflow_candidate_allowed
    assert not initial.skill_candidate_allowed
    assert route_permissions("workflow", approved_workflow=True, skill_eligible=True).skill_candidate_allowed


def test_non_workflow_and_unknown_block_workflow_and_skill():
    for route in ("non_workflow", "unknown"):
        result = route_permissions(route, approved_workflow=True, skill_eligible=True)
        assert not result.workflow_candidate_allowed
        assert not result.skill_candidate_allowed
    assert route_permissions("unknown").manual_review_required


def test_reclassification_invalidates_forbidden_candidates():
    assert reclassification_invalidates_candidates("workflow", "non_workflow")
    assert reclassification_invalidates_candidates("workflow", "unknown")
    assert not reclassification_invalidates_candidates("workflow", "workflow")
