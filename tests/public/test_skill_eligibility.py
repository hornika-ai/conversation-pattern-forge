from conversation_pattern_forge.core.skill_eligibility import skill_is_eligible


def test_skill_requires_approved_workflow_and_all_criteria():
    criteria = {"bounded": True, "inputs_known": True, "stopping_conditions_known": True}
    assert skill_is_eligible(workflow_approved=True, criteria=criteria)
    assert not skill_is_eligible(workflow_approved=False, criteria=criteria)
    assert not skill_is_eligible(workflow_approved=True, criteria={**criteria, "bounded": False})
