"""Deterministic first-milestone runner for the five synthetic conversations.

This module is intentionally offline. It reads only versioned repository fixtures
and configuration, enforces safe demo mode, and never invokes a provider.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from conversation_pattern_forge.atlas.candidates import ConversationCandidate, derive_candidates
from conversation_pattern_forge.atlas.clusters import CandidateCluster, cluster_by_shared_theme
from conversation_pattern_forge.atlas.index import LexicalIndex, SyntheticConversation, build_lexical_index, load_synthetic_corpus
from conversation_pattern_forge.atlas.scoring import SCORER_VERSION
from conversation_pattern_forge.atlas.signals import SIGNAL_EXTRACTOR_VERSION
from conversation_pattern_forge.discovery.corpus_approval import CorpusApproval, approve_synthetic_cluster
from conversation_pattern_forge.discovery.discovery_request import DiscoveryRequest
from conversation_pattern_forge.discovery.drilldown import DrillDownState, inspected_state
from conversation_pattern_forge.discovery.scan_run import ScanRun
from conversation_pattern_forge.discovery.scan_spec import ScanSpec
from conversation_pattern_forge.privacy.frozen_slice import FrozenEvidenceSlice, freeze_synthetic_slice
from conversation_pattern_forge.privacy.sharing_policy import safe_demo_mode_enabled
from conversation_pattern_forge.serialization import canonical_hash, canonical_json, pretty_json


ADAPTER_VERSION = "synthetic-fixture-adapter/1.0.0"
MILESTONE_VERSION = "deterministic-atlas-slice/1.0.0"


@dataclass(frozen=True, slots=True)
class MilestoneResult:
    discovery_request: DiscoveryRequest
    scan_spec: ScanSpec
    conversations: tuple[SyntheticConversation, ...]
    lexical_index: LexicalIndex
    candidates: tuple[ConversationCandidate, ...]
    cluster: CandidateCluster
    drill_down: DrillDownState
    approval: CorpusApproval
    frozen_slice: FrozenEvidenceSlice
    scan_run: ScanRun

    def summary(self) -> dict[str, Any]:
        return {
            "milestone_version": MILESTONE_VERSION,
            "scan_run_id": self.scan_run.scan_run_id,
            "input_hash": self.scan_run.input_hash,
            "result_hash": self.scan_run.result_hash,
            "lexical_index_hash": self.lexical_index.index_hash,
            "candidate_hashes": {
                item.candidate_id: item.candidate_hash
                for item in sorted(self.candidates, key=lambda candidate: candidate.candidate_id)
            },
            "cluster_hash": self.cluster.cluster_hash,
            "approval_hash": self.approval.approval_hash,
            "slice_hash": self.frozen_slice.slice_hash,
            "conversation_count": len(self.conversations),
            "message_count": sum(len(item.messages) for item in self.conversations),
            "workflow_signal_candidate_ids": sorted(
                item.candidate_id for item in self.candidates if item.signals.workflow_signal
            ),
            "unmapped_candidate_ids": sorted(
                item.candidate_id for item in self.candidates if item.signals.unmapped_refs
            ),
        }


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _file_hash(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def run_first_milestone(root: Path) -> MilestoneResult:
    root = root.resolve()
    if not safe_demo_mode_enabled():
        raise RuntimeError("safe_demo_mode must remain enabled for the Public Build Lane")
    corpus_path = root / "fixtures/synthetic/corpus_atlas_demo.jsonl"
    taxonomy = _load_json(root / "configs/atlas_taxonomy.v1.json")
    weights_config = _load_json(root / "configs/scan_weights.v1.json")
    detection = _load_json(root / "configs/detection_policy.v1.json")
    conversations = load_synthetic_corpus(corpus_path)
    if len(conversations) != 5:
        raise ValueError("the first synthetic FrozenEvidenceSlice requires exactly five conversations")

    request = DiscoveryRequest(
        request_id="discovery-synthetic-five-v1",
        version=1,
        request_kind="discover",
        human_request="Inspect the five synthetic video-work conversations and their negative neighbors.",
        created_at="2026-07-16T00:00:00Z",
        scan_spec_id="scan-spec-synthetic-v1",
        compiled_by="synthetic_fixture",
    )
    spec = ScanSpec(
        scan_spec_id="scan-spec-synthetic-v1",
        version="1.0.0",
        dimensions=tuple(taxonomy["dimensions"]),
        weights_version=weights_config["version"],
        taxonomy_version=taxonomy["version"],
        query_constraints={
            "source_class": "synthetic",
            "safe_demo_mode": True,
            "minimum_guided_gestures_for_workflow_signal": 2,
        },
    )
    lexical_index = build_lexical_index(conversations)
    candidates = derive_candidates(conversations, weights_config["weights"])
    cluster = cluster_by_shared_theme(
        candidates,
        policy_version=detection["version"],
        tie_breaker=detection["tie_breaker"],
    )
    drill_down = inspected_state(cluster, tie_breaker=detection["tie_breaker"])
    approval = approve_synthetic_cluster(cluster, drill_down, approved_at="2026-07-16T00:00:00Z")
    frozen_slice = freeze_synthetic_slice(
        conversations,
        candidates,
        approval,
        source_pack_hash=_file_hash(corpus_path),
        adapter_version=ADAPTER_VERSION,
    )
    result_payload = {
        "lexical_index": lexical_index.to_dict(),
        "candidates": [candidate.to_dict() for candidate in candidates],
        "cluster": cluster.to_dict(),
        "drill_down": drill_down.to_dict(),
        "approval": approval.to_dict(),
        "frozen_slice": frozen_slice.to_dict(),
    }
    result_hash = canonical_hash(result_payload)
    scan_run = ScanRun(
        scan_run_id=f"scan-run-synthetic-{result_hash.removeprefix('sha256:')[:12]}",
        scan_spec_id=spec.scan_spec_id,
        pack_id="synthetic-corpus-atlas-demo-v2",
        adapter_version=ADAPTER_VERSION,
        index_version=lexical_index.index_version,
        counts={
            "conversations": len(conversations),
            "messages": sum(len(item.messages) for item in conversations),
            "candidates": len(candidates),
            "clusters": 1,
            "approved_conversations": len(frozen_slice.records),
        },
        input_hash=lexical_index.input_hash,
        result_hash=result_hash,
        source_class="synthetic",
        safe_demo_mode=True,
        versions={
            "milestone": MILESTONE_VERSION,
            "scan_spec": spec.version,
            "taxonomy": taxonomy["version"],
            "weights": weights_config["version"],
            "detection_policy": detection["version"],
            "signal_extractor": SIGNAL_EXTRACTOR_VERSION,
            "candidate_scorer": SCORER_VERSION,
            "adapter": ADAPTER_VERSION,
            "index": lexical_index.index_version,
        },
        hashes={
            "scan_spec": spec.spec_hash,
            "source_fixture_file": _file_hash(corpus_path),
            "lexical_index": lexical_index.index_hash,
            "candidates": canonical_hash([candidate.to_dict() for candidate in candidates]),
            "cluster": cluster.cluster_hash,
            "approval": approval.approval_hash,
            "frozen_evidence_slice": frozen_slice.slice_hash,
        },
        weights=weights_config["weights"],
        thresholds={
            "candidate_cluster_threshold": detection["candidate_cluster_threshold"],
            "minimum_shared_dimensions": detection["minimum_shared_dimensions"],
            "minimum_guided_gestures_for_workflow_signal": 2,
        },
        tie_breakers=(detection["tie_breaker"], "score_descending_then_conversation_id_ascending"),
        candidate_ids=tuple(candidate.candidate_id for candidate in candidates),
        cluster_ids=(cluster.cluster_id,),
    )
    return MilestoneResult(
        discovery_request=request,
        scan_spec=spec,
        conversations=conversations,
        lexical_index=lexical_index,
        candidates=candidates,
        cluster=cluster,
        drill_down=drill_down,
        approval=approval,
        frozen_slice=frozen_slice,
        scan_run=scan_run,
    )


def rendered_outputs(result: MilestoneResult) -> dict[str, str]:
    """Return the checked-in public artifacts without writing to disk."""
    return {
        "discovery_request.json": pretty_json(result.discovery_request.to_dict()),
        "scan_spec.json": pretty_json(result.scan_spec.to_dict()),
        "lexical_index.json": pretty_json(result.lexical_index.to_dict()),
        "conversation_candidates.jsonl": "".join(
            canonical_json(candidate.to_dict()) + "\n" for candidate in result.candidates
        ),
        "candidate_cluster.json": pretty_json(result.cluster.to_dict()),
        "drill_down_state.json": pretty_json(result.drill_down.to_dict()),
        "corpus_approval.json": pretty_json(result.approval.to_dict()),
        "frozen_evidence_slice.json": pretty_json(result.frozen_slice.to_dict()),
        "scan_run.json": pretty_json(result.scan_run.to_dict()),
        "milestone_summary.json": pretty_json(result.summary()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--check-fixtures", action="store_true")
    args = parser.parse_args()
    result = run_first_milestone(args.root)
    if args.check_fixtures:
        expected = rendered_outputs(result)
        fixture_dir = args.root / "fixtures/synthetic"
        mismatches = [name for name, content in expected.items() if (fixture_dir / name).read_text(encoding="utf-8") != content]
        if mismatches:
            raise SystemExit("deterministic fixture mismatch: " + ", ".join(mismatches))
    print(pretty_json(result.summary()), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
