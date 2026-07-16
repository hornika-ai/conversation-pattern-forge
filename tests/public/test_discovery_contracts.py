from conversation_pattern_forge.discovery.discovery_request import DiscoveryRequest
from conversation_pattern_forge.discovery.scan_run import ScanRun
from conversation_pattern_forge.discovery.scan_spec import ScanSpec
from conversation_pattern_forge.milestone import run_first_milestone


def test_discovery_request_scan_spec_and_scan_run_round_trip(root_dir):
    result = run_first_milestone(root_dir)

    request = DiscoveryRequest.from_json(result.discovery_request.to_json())
    spec = ScanSpec.from_json(result.scan_spec.to_json())
    run = ScanRun.from_json(result.scan_run.to_json())

    assert request == result.discovery_request
    assert spec == result.scan_spec
    assert run == result.scan_run
    assert spec.spec_hash == result.scan_spec.spec_hash


def test_scan_contract_records_versions_weights_thresholds_and_tie_breakers(root_dir):
    run = run_first_milestone(root_dir).scan_run

    assert run.safe_demo_mode is True
    assert run.versions["milestone"] == "deterministic-atlas-slice/1.0.0"
    assert run.weights["user_goal_constraint_correction_refusal_decision"] == 3.0
    assert run.thresholds["minimum_guided_gestures_for_workflow_signal"] == 2
    assert run.tie_breakers == (
        "pseudonymous_conversation_id_ascending",
        "score_descending_then_conversation_id_ascending",
    )
