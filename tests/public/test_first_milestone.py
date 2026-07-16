from conversation_pattern_forge.milestone import rendered_outputs, run_first_milestone


def test_identical_inputs_versions_and_scan_spec_produce_identical_hashes(root_dir):
    first = run_first_milestone(root_dir)
    second = run_first_milestone(root_dir)

    assert first.scan_spec == second.scan_spec
    assert first.scan_run.input_hash == second.scan_run.input_hash
    assert first.scan_run.result_hash == second.scan_run.result_hash
    assert first.lexical_index.index_hash == second.lexical_index.index_hash
    assert first.frozen_slice.slice_hash == second.frozen_slice.slice_hash
    assert [item.candidate_hash for item in first.candidates] == [
        item.candidate_hash for item in second.candidates
    ]


def test_candidate_cluster_approval_and_frozen_slice_preserve_lineage(root_dir):
    result = run_first_milestone(root_dir)
    approved_ids = set(result.approval.approved_candidate_ids)

    assert result.cluster.pattern_claimed is False
    assert len(result.cluster.candidate_ids) == 5
    assert set(result.cluster.candidate_ids) == approved_ids
    assert result.drill_down.status == "ready_for_approval"
    assert result.approval.permissions.approved_for_local_analysis is True
    assert result.approval.permissions.approved_for_model_processing is False
    assert result.approval.permissions.approved_for_public_demo is True
    assert result.approval.permissions.approved_for_repository is True
    assert len(result.frozen_slice.records) == 5
    for record in result.frozen_slice.records:
        assert record["candidate_id"] in approved_ids
        assert record["candidate_cluster_id"] == result.cluster.cluster_id
        assert record["corpus_approval_id"] == result.approval.approval_id
        assert record["source_class"] == "synthetic"
        assert record["record_hash"].startswith("sha256:")


def test_positive_negative_and_unmapped_candidates_remain_inspectable(root_dir):
    result = run_first_milestone(root_dir)
    by_conversation = {
        item.pseudonymous_conversation_id: item for item in result.candidates
    }

    assert all(by_conversation[key].signals.workflow_signal for key in ("syn-conv-001", "syn-conv-002", "syn-conv-003"))
    assert by_conversation["syn-conv-004"].signals.human_intent_refs == ()
    assert by_conversation["syn-conv-004"].signals.workflow_signal is False
    assert by_conversation["syn-conv-005"].signals.unmapped_refs == ("syn-conv-005/m005-u1",)
    assert by_conversation["syn-conv-005"].signals.workflow_signal is False
    assert all(item.reasons and item.evidence_refs for item in result.candidates)


def test_checked_in_outputs_equal_fresh_deterministic_render(root_dir):
    rendered = rendered_outputs(run_first_milestone(root_dir))
    fixture_dir = root_dir / "fixtures/synthetic"

    for name, expected in rendered.items():
        assert (fixture_dir / name).read_text(encoding="utf-8") == expected
