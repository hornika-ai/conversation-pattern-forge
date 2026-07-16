import pytest

from conversation_pattern_forge.providers.base import ProviderPayloadApproval, ProviderPayloadRejected, assert_provider_payload_allowed
from conversation_pattern_forge.providers.captured_openai_replay import capture_matches_contract
from conversation_pattern_forge.providers.synthetic_fixture import provenance_label


def test_provider_rejects_unapproved_or_private_payload():
    with pytest.raises(ProviderPayloadRejected):
        assert_provider_payload_allowed(ProviderPayloadApproval(redacted=False, minimal=True, approved_for_model_processing=True))
    with pytest.raises(ProviderPayloadRejected):
        assert_provider_payload_allowed(ProviderPayloadApproval(redacted=True, minimal=True, approved_for_model_processing=True, contains_private_identifiers=True))


def test_provider_accepts_only_explicit_minimal_redacted_approval():
    assert_provider_payload_allowed(ProviderPayloadApproval(redacted=True, minimal=True, approved_for_model_processing=True))


def test_captured_replay_requires_approval_and_exact_contract():
    expected = {"input_contract_hash": "h", "prompt_version": "p1", "schema_version": "s1", "parameters": {"temperature": 0}}
    capture = {**expected, "capture_kind": "captured_openai_replay", "approval_status": "approved_replay"}
    assert capture_matches_contract(capture, expected)
    assert not capture_matches_contract({**capture, "prompt_version": "p2"}, expected)
    assert not capture_matches_contract({**capture, "approval_status": "private_unapproved"}, expected)


def test_synthetic_fixture_does_not_claim_openai_provenance():
    label = provenance_label()
    assert "Synthetic fixture" in label
    assert "not an OpenAI response" in label
