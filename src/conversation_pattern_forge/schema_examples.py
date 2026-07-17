"""Representative synthetic objects for validating every versioned contract.

Objects for post-milestone components are contract examples only. They do not
claim that Episode, pattern, workflow, skill, promotion, or Action Preview
behavior has been implemented.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from conversation_pattern_forge.milestone import MilestoneResult


HASH = "sha256:" + "0" * 64
NOW = "2026-07-16T00:00:00Z"


def representative_schema_objects(root: Path, result: MilestoneResult) -> dict[str, dict[str, Any]]:
    candidate = sorted(result.candidates, key=lambda item: item.candidate_id)[0]
    provider_capture = json.loads(
        (root / "fixtures/synthetic/provider_capture.synthetic.json").read_text(encoding="utf-8")
    )
    return {
        "action_preview.schema.json": {
            "preview_id": "schema-example-preview",
            "skill_id": "schema-example-skill",
            "skill_version": 1,
            "skill_review_id": "schema-example-review",
            "fixture_id": "schema-example-fixture",
            "inputs": {},
            "outputs": {},
            "provider_mode": "synthetic_fixture",
            "label": "preview",
            "installed": False,
        },
        "candidate_cluster.schema.json": result.cluster.to_dict(),
        "comparable_occurrence.schema.json": {
            "occurrence_id": "schema-example-occurrence",
            "episode_id": "schema-example-episode",
            "pseudonymous_conversation_id": "syn-conv-example",
            "normalized_features": {},
            "normalization_version": "schema-example/1.0.0",
            "input_hash": HASH,
        },
        "conversation_candidate.schema.json": candidate.to_dict(),
        "corpus_approval.schema.json": result.approval.to_dict(),
        "discovery_request.schema.json": result.discovery_request.to_dict(),
        "drill_down_state.schema.json": result.drill_down.to_dict(),
        "episode.schema.json": {
            "episode_id": "schema-example-episode",
            "pseudonymous_conversation_id": "syn-conv-example",
            "start_message_ref": "syn-example/u1",
            "end_message_ref": "syn-example/a1",
            "message_refs": ["syn-example/u1", "syn-example/a1"],
            "observed_features": {},
            "extractor_version": "schema-example/1.0.0",
            "input_hash": HASH,
        },
        "frozen_evidence_slice.schema.json": result.frozen_slice.to_dict(),
        "neutral_export_manifest.schema.json": {
            "export_id": "schema-example-export",
            "export_version": 1,
            "created_at": NOW,
            "source_object_ids": ["schema-example-object"],
            "evidence_lineage": ["schema-example-evidence"],
            "review_decision_ids": [],
            "schema_versions": {"example": "1.0.0"},
            "content_hashes": {"example": HASH},
            "contains_private_data": False,
        },
        "parser_pack_v5_adapter_contract.schema.json": {
            "contract_version": "1.0.0",
            "pack_schema": "synthetic-v5-contract-example",
            "pack_id": "schema-example-pack",
            "conversation_count": 0,
            "message_count": 0,
            "source_hash": HASH,
        },
        "parser_shaped_conversation_record.schema.json": {
            "conversation_id": "fixture-conversation-example",
            "position": 0,
        },
        "parser_shaped_message_record.schema.json": {
            "message_id": "fixture-message-example",
            "conversation_id": "fixture-conversation-example",
            "role": "user",
            "content": "Create a synthetic example.",
            "position": 0,
        },
        "pattern_assessment.schema.json": {
            "assessment_id": "schema-example-assessment",
            "assessment_version": 1,
            "pattern_id": "schema-example-pattern",
            "supporting_occurrence_ids": ["schema-example-occurrence-1", "schema-example-occurrence-2"],
            "primary_route": "unknown",
            "assessment_facets": [],
            "rationale": "Contract validation example only.",
            "uncertainties": ["Component not implemented."],
            "provider": "synthetic_fixture",
            "model": None,
            "prompt_version": "schema-example/1.0.0",
            "schema_version": "1.0.0",
            "parameters": {},
            "structured_response": {},
            "status": "proposed",
        },
        "promotion_plan.schema.json": {
            "plan_id": "schema-example-plan",
            "source_object_type": "schema_example",
            "source_object_id": "schema-example-object",
            "source_version": 1,
            "review_state": "not_implemented",
            "eligibility_reason": [],
            "missing_conditions": ["Functional milestone not implemented."],
            "policy_version": "1.0.0",
            "proposed_destination": "schema-example-destination",
            "mode": "preview_only",
        },
        "provider_capture.schema.json": provider_capture,
        "recurring_pattern.schema.json": {
            "pattern_id": "schema-example-pattern",
            "occurrence_ids": ["schema-example-occurrence-1", "schema-example-occurrence-2"],
            "distinct_conversation_count": 2,
            "compared_features": ["example-a", "example-b"],
            "weights": {},
            "thresholds": {},
            "detector_version": "schema-example/1.0.0",
            "input_hash": HASH,
        },
        "review_decision.schema.json": {
            "review_id": "schema-example-review",
            "target_type": "pattern_assessment",
            "target_id": "schema-example-assessment",
            "target_version": 1,
            "decision": "needs_revision",
            "rationale": "Contract validation example only.",
            "proposed_patch": None,
            "reclassification": None,
            "evidence_ids_inspected": [],
            "supersedes_review_id": None,
            "reviewed_at": NOW,
        },
        "route_packet.schema.json": {
            "route_packet_id": "schema-example-route",
            "source_objects": [{"id": "schema-example-object", "version": 1}],
            "evidence_lineage": ["schema-example-evidence"],
            "review_decision_ids": [],
            "destination": "schema-example-destination",
            "route_kind": "preview_only",
            "conditions": ["Component not implemented."],
            "project_pointers": [],
            "reprise_pointers": [],
            "compatibility_notes": [],
        },
        "scan_run.schema.json": result.scan_run.to_dict(),
        "scan_spec.schema.json": result.scan_spec.to_dict(),
        "skill_candidate.schema.json": {
            "skill_id": "schema-example-skill",
            "version": 1,
            "name": "Schema example",
            "purpose": "Contract validation only.",
            "intended_trigger": "Never in runtime.",
            "inputs": [],
            "bounded_procedure": ["Do not execute."],
            "outputs": [],
            "required_tools_or_models": [],
            "constraints": ["Component not implemented."],
            "stopping_conditions": ["Always stop."],
            "do_not_use_when": ["Always."],
            "source_workflow_id": "schema-example-workflow",
            "source_workflow_version": 1,
            "skill_eligibility_check_id": "schema-example-check",
            "status": "proposed",
        },
        "skill_eligibility.schema.json": {
            "check_id": "schema-example-check",
            "workflow_id": "schema-example-workflow",
            "workflow_version": 1,
            "workflow_review_id": "schema-example-review",
            "criteria": {"contract_example_only": False},
            "eligible": False,
            "rationale": ["Component not implemented."],
            "checked_at": NOW,
        },
        "target_projection.schema.json": {
            "projection_id": "schema-example-projection",
            "route_packet_id": "schema-example-route",
            "destination": "schema-example-destination",
            "destination_contract_version": "1.0.0",
            "projected_object": {},
            "mode": "preview_only",
            "provenance_visible": True,
        },
        "workflow_candidate.schema.json": {
            "workflow_id": "schema-example-workflow",
            "version": 1,
            "assessment_id": "schema-example-assessment",
            "assessment_version": 1,
            "steps": [{"status": "contract_example_only"}],
            "inputs": [],
            "outputs": [],
            "constraints": ["Component not implemented."],
            "status": "proposed",
        },
    }
