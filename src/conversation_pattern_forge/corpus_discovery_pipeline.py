"""Deterministic public corpus-wide discovery through proposed workflows."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from conversation_pattern_forge.adapters.parser_pack_v5 import (
    ADAPTER_VERSION,
    ADAPTER_CONTRACT_VERSION,
    adapt_public_parser_shaped_pack,
)
from conversation_pattern_forge.atlas.candidates import (
    ConversationCandidate,
    derive_corpus_wide_candidates,
)
from conversation_pattern_forge.atlas.clusters import CandidateCluster
from conversation_pattern_forge.atlas.generic_clusters import (
    GENERIC_CLUSTER_POLICY_VERSION,
    cluster_candidates,
)
from conversation_pattern_forge.atlas.index import INDEX_VERSION, build_lexical_index
from conversation_pattern_forge.atlas.scoring import SCORER_VERSION
from conversation_pattern_forge.atlas.signals import SIGNAL_EXTRACTOR_VERSION
from conversation_pattern_forge.core.assessment import (
    ASSESSOR_VERSION,
    VersionedPatternAssessment,
    assess_pattern,
)
from conversation_pattern_forge.core.episodes import (
    EPISODE_EXTRACTOR_VERSION,
    Episode,
    extract_episodes,
)
from conversation_pattern_forge.core.occurrences import (
    NORMALIZATION_VERSION,
    ComparableOccurrence,
    normalize_episodes,
)
from conversation_pattern_forge.core.patterns import (
    DETECTOR_VERSION,
    SCIKIT_LEARN_VERSION,
    PatternDetectionResult,
    RecurringPattern,
    detect_recurring_patterns,
)
from conversation_pattern_forge.core.workflow import (
    DERIVATION_VERSION,
    WorkflowCandidate,
    WorkflowDerivationResult,
    derive_workflow_candidate,
)
from conversation_pattern_forge.corpus.models import CORPUS_MODEL_VERSION, CorpusPack
from conversation_pattern_forge.discovery.corpus_analysis_approval import (
    CONTRACT_VERSION as APPROVAL_CONTRACT_VERSION,
    CorpusAnalysisApproval,
    approve_complete_synthetic_corpus,
)
from conversation_pattern_forge.discovery.scan_run import ScanRun
from conversation_pattern_forge.discovery.scan_spec import ScanSpec
from conversation_pattern_forge.privacy.frozen_slice import (
    FrozenEvidenceSlice,
    freeze_approved_corpus,
)
from conversation_pattern_forge.privacy.sharing_policy import safe_demo_mode_enabled
from conversation_pattern_forge.serialization import canonical_hash, canonical_json, pretty_json


PIPELINE_VERSION = "corpus-discovery-pipeline/1.0.0"
PUBLIC_LANE = "public-fixture"
SUPPORTED_FORMAT = ADAPTER_CONTRACT_VERSION
DISCOVERY_TIE_BREAKER = "score_descending_then_conversation_id_ascending"
OUTPUT_FILES = (
    "corpus_analysis_approval.json",
    "scan_spec.json",
    "scan_run.json",
    "conversation_candidates.jsonl",
    "candidate_clusters.jsonl",
    "frozen_evidence_slice.json",
    "episodes.jsonl",
    "comparable_occurrences.jsonl",
    "pattern_detection_summary.json",
    "recurring_patterns.jsonl",
    "pattern_assessments.jsonl",
    "workflow_candidates.jsonl",
    "run_summary.json",
)


@dataclass(frozen=True, slots=True)
class CorpusDiscoveryResult:
    pack: CorpusPack
    approval: CorpusAnalysisApproval
    scan_spec: ScanSpec
    scan_run: ScanRun
    candidates: tuple[ConversationCandidate, ...]
    clusters: tuple[CandidateCluster, ...]
    frozen_slice: FrozenEvidenceSlice
    episodes: tuple[Episode, ...]
    occurrences: tuple[ComparableOccurrence, ...]
    detection: PatternDetectionResult
    assessments: tuple[VersionedPatternAssessment, ...]
    workflow_derivations: tuple[WorkflowDerivationResult, ...]
    workflows: tuple[WorkflowCandidate, ...]
    result_hash: str

    def summary(self) -> dict[str, Any]:
        return {
            "pipeline_version": PIPELINE_VERSION,
            "pack_id": self.pack.pack_id,
            "source_class": self.pack.source_class,
            "scan_spec_id": self.scan_spec.scan_spec_id,
            "scan_spec_hash": self.scan_spec.spec_hash,
            "scan_run_id": self.scan_run.scan_run_id,
            "scan_result_hash": self.scan_run.result_hash,
            "corpus_analysis_approval_id": self.approval.approval_id,
            "corpus_analysis_approval_hash": self.approval.approval_hash,
            "frozen_slice_id": self.frozen_slice.slice_id,
            "frozen_slice_hash": self.frozen_slice.slice_hash,
            "counts": {
                "conversations": len(self.pack.conversations),
                "messages": self.pack.message_count,
                "candidates": len(self.candidates),
                "clusters": len(self.clusters),
                "frozen_records": len(self.frozen_slice.records),
                "episodes": len(self.episodes),
                "occurrences": len(self.occurrences),
                "patterns": len(self.detection.patterns),
                "assessments": len(self.assessments),
                "workflow_candidates": len(self.workflows),
            },
            "lineage": {
                "candidate_ids": [item.candidate_id for item in self.candidates],
                "cluster_ids": [item.cluster_id for item in self.clusters],
                "episode_ids": [item.episode_id for item in self.episodes],
                "occurrence_ids": [item.occurrence_id for item in self.occurrences],
                "pattern_ids": [item.pattern_id for item in self.detection.patterns],
                "assessment_ids": [item.assessment_id for item in self.assessments],
                "workflow_ids": [item.workflow_id for item in self.workflows],
            },
            "workflow_derivation_reports": [
                item.report() for item in self.workflow_derivations
            ],
            "result_hash": self.result_hash,
            "provider_call_performed": False,
            "human_review_status": "not_started",
            "approved_workflow_status": "not_created",
            "skill_candidate_status": "not_created",
        }


def _load_json(root: Path, relative: str) -> dict[str, Any]:
    return json.loads((root / relative).read_text(encoding="utf-8"))


def _corpus_wide_spec(
    pack: CorpusPack,
    *,
    taxonomy: dict[str, Any],
    weights_config: dict[str, Any],
) -> ScanSpec:
    seed = {
        "pack_source_hash": pack.source_hash,
        "corpus_content_hash": pack.content_hash,
        "taxonomy_version": taxonomy["version"],
        "weights_version": weights_config["version"],
        "discovery_mode": "corpus_wide",
    }
    suffix = canonical_hash(seed).removeprefix("sha256:")[:16]
    return ScanSpec(
        scan_spec_id=f"scan-spec-corpus-{suffix}",
        version="1.0.0",
        dimensions=tuple(taxonomy["dimensions"]),
        weights_version=weights_config["version"],
        taxonomy_version=taxonomy["version"],
        query_constraints={
            "discovery_mode": "corpus_wide",
            "question_required": False,
            "question_terms": [],
            "source_class": pack.source_class,
            "safe_demo_mode": True,
            "minimum_guided_gestures_for_workflow_signal": 2,
        },
    )


def run_corpus_discovery(
    pack: CorpusPack,
    *,
    repository_root: Path,
    adapter_version: str,
    approved_at: str,
    segmentation_version: str,
) -> CorpusDiscoveryResult:
    """Run the complete public corpus-wide pipeline in memory."""
    if not safe_demo_mode_enabled():
        raise RuntimeError("safe_demo_mode must remain enabled for corpus discovery")
    if pack.source_class != "synthetic":
        raise RuntimeError("public corpus discovery accepts only synthetic packs")
    root = repository_root.resolve()
    taxonomy = _load_json(root, "configs/atlas_taxonomy.v1.json")
    weights_config = _load_json(root, "configs/scan_weights.v1.json")
    similarity = _load_json(root, "configs/pattern_similarity.v1.json")
    detection_policy = _load_json(root, "configs/detection_policy.v1.json")
    assessment_rules = _load_json(root, "configs/assessment_rules.v1.json")
    workflow_rules = _load_json(root, "configs/workflow_derivation_rules.v1.json")
    segmentation = _load_json(root, "configs/segmentation_rules.v1.json")
    if segmentation_version != segmentation["version"]:
        raise ValueError("segmentation version must match the configured public rules")
    if (
        segmentation["llm_segmentation_allowed"]
        or not segmentation["requires_resolvable_message_bounds"]
    ):
        raise ValueError("corpus discovery requires deterministic resolvable message bounds")

    spec = _corpus_wide_spec(pack, taxonomy=taxonomy, weights_config=weights_config)
    lexical_index = build_lexical_index(pack.conversations)
    candidates = derive_corpus_wide_candidates(
        pack.conversations,
        weights_config["weights"],
        scan_spec_hash=spec.spec_hash,
    )
    clusters = cluster_candidates(
        candidates,
        policy_version=GENERIC_CLUSTER_POLICY_VERSION,
        tie_breaker=DISCOVERY_TIE_BREAKER,
    )
    approval = approve_complete_synthetic_corpus(pack, approved_at=approved_at)
    frozen_slice = freeze_approved_corpus(
        pack,
        approval,
        adapter_version=adapter_version,
        redaction_version="not_applicable_synthetic_v1",
    )
    if len(frozen_slice.records) != len(pack.conversations):
        raise ValueError("corpus-wide freeze must retain every approved conversation")
    episodes = extract_episodes(frozen_slice, segmentation_version=segmentation_version)
    occurrences = normalize_episodes(episodes)
    detection = detect_recurring_patterns(
        occurrences,
        similarity_config=similarity,
        detection_policy=detection_policy,
    )
    occurrences_by_id = {item.occurrence_id: item for item in occurrences}
    assessments = tuple(
        assess_pattern(pattern, occurrences_by_id, rules=assessment_rules)
        for pattern in sorted(detection.patterns, key=lambda item: item.pattern_id)
    )
    patterns_by_id = {item.pattern_id: item for item in detection.patterns}
    workflow_derivations = tuple(
        derive_workflow_candidate(
            assessment,
            patterns_by_id[assessment.pattern_id],
            occurrences_by_id,
            rules=workflow_rules,
        )
        for assessment in assessments
    )
    workflows = tuple(
        sorted(
            (
                item.candidate
                for item in workflow_derivations
                if item.candidate is not None
            ),
            key=lambda item: item.workflow_id,
        )
    )
    hashes = {
        "source_pack": pack.source_hash,
        "corpus": pack.content_hash,
        "scan_spec": spec.spec_hash,
        "lexical_index": lexical_index.index_hash,
        "candidates": canonical_hash([item.to_dict() for item in candidates]),
        "clusters": canonical_hash([item.to_dict() for item in clusters]),
        "approval": approval.approval_hash,
        "frozen_slice": frozen_slice.slice_hash,
        "episodes": canonical_hash([item.to_dict() for item in episodes]),
        "occurrences": canonical_hash([item.to_dict() for item in occurrences]),
        "patterns": canonical_hash([item.to_dict() for item in detection.patterns]),
        "assessments": canonical_hash([item.to_dict() for item in assessments]),
        "workflow_candidates": canonical_hash([item.to_dict() for item in workflows]),
    }
    pipeline_payload = {
        "pipeline_version": PIPELINE_VERSION,
        "scan_spec": spec.to_dict(),
        "hashes": hashes,
        "workflow_derivations": [item.report() for item in workflow_derivations],
    }
    result_hash = canonical_hash(pipeline_payload)
    counts = {
        "conversations": len(pack.conversations),
        "messages": pack.message_count,
        "candidates": len(candidates),
        "clusters": len(clusters),
        "frozen_records": len(frozen_slice.records),
        "episodes": len(episodes),
        "occurrences": len(occurrences),
        "patterns": len(detection.patterns),
        "assessments": len(assessments),
        "workflow_candidates": len(workflows),
    }
    scan_run = ScanRun(
        scan_run_id=f"scan-run-corpus-{result_hash.removeprefix('sha256:')[:16]}",
        scan_spec_id=spec.scan_spec_id,
        pack_id=pack.pack_id,
        adapter_version=adapter_version,
        index_version=lexical_index.index_version,
        counts=counts,
        input_hash=pack.source_hash,
        result_hash=result_hash,
        source_class=pack.source_class,
        safe_demo_mode=True,
        versions={
            "pipeline": PIPELINE_VERSION,
            "corpus_model": CORPUS_MODEL_VERSION,
            "adapter": adapter_version,
            "scan_spec": spec.version,
            "taxonomy": taxonomy["version"],
            "weights": weights_config["version"],
            "signal_extractor": SIGNAL_EXTRACTOR_VERSION,
            "candidate_scorer": SCORER_VERSION,
            "cluster_policy": GENERIC_CLUSTER_POLICY_VERSION,
            "index": INDEX_VERSION,
            "corpus_analysis_approval": APPROVAL_CONTRACT_VERSION,
            "episode_extractor": EPISODE_EXTRACTOR_VERSION,
            "segmentation": segmentation["version"],
            "occurrence_normalizer": NORMALIZATION_VERSION,
            "pattern_detector": DETECTOR_VERSION,
            "scikit_learn": SCIKIT_LEARN_VERSION,
            "pattern_assessor": ASSESSOR_VERSION,
            "workflow_deriver": DERIVATION_VERSION,
        },
        hashes=hashes,
        weights=weights_config["weights"],
        thresholds={
            "minimum_guided_gestures_for_workflow_signal": 2,
            "minimum_distinct_conversations": detection_policy[
                "minimum_distinct_conversations"
            ],
            "minimum_shared_dimensions": detection_policy["minimum_shared_dimensions"],
            "pattern_similarity_threshold": detection_policy[
                "pattern_similarity_threshold"
            ],
            "minimum_workflow_supporting_occurrences": workflow_rules[
                "minimum_supporting_occurrences"
            ],
        },
        tie_breakers=(
            DISCOVERY_TIE_BREAKER,
            "cluster_score_descending_then_cluster_id_ascending",
            detection_policy["tie_breaker"],
            workflow_rules["tie_breaker"],
        ),
        candidate_ids=tuple(item.candidate_id for item in candidates),
        cluster_ids=tuple(item.cluster_id for item in clusters),
    )
    return CorpusDiscoveryResult(
        pack=pack,
        approval=approval,
        scan_spec=spec,
        scan_run=scan_run,
        candidates=candidates,
        clusters=clusters,
        frozen_slice=frozen_slice,
        episodes=episodes,
        occurrences=occurrences,
        detection=detection,
        assessments=assessments,
        workflow_derivations=workflow_derivations,
        workflows=workflows,
        result_hash=result_hash,
    )


def _pattern_summary(result: CorpusDiscoveryResult) -> dict[str, Any]:
    return {
        "detector_version": DETECTOR_VERSION,
        "detector_input_hash": result.detection.detector_input_hash,
        "eligible_occurrence_ids": list(result.detection.eligible_occurrence_ids),
        "ineligible_occurrences": {
            key: list(value)
            for key, value in sorted(result.detection.ineligible_reasons.items())
        },
        "pairwise_comparisons": [item.to_dict() for item in result.detection.comparisons],
        "pattern_count": len(result.detection.patterns),
        "pattern_hash": canonical_hash(
            [item.to_dict() for item in result.detection.patterns]
        ),
    }


def rendered_outputs(result: CorpusDiscoveryResult) -> dict[str, str]:
    rendered = {
        "corpus_analysis_approval.json": pretty_json(result.approval.to_dict()),
        "scan_spec.json": pretty_json(result.scan_spec.to_dict()),
        "scan_run.json": pretty_json(result.scan_run.to_dict()),
        "conversation_candidates.jsonl": "".join(
            canonical_json(item.to_dict()) + "\n" for item in result.candidates
        ),
        "candidate_clusters.jsonl": "".join(
            canonical_json(item.to_dict()) + "\n" for item in result.clusters
        ),
        "frozen_evidence_slice.json": pretty_json(result.frozen_slice.to_dict()),
        "episodes.jsonl": "".join(
            canonical_json(item.to_dict()) + "\n" for item in result.episodes
        ),
        "comparable_occurrences.jsonl": "".join(
            canonical_json(item.to_dict()) + "\n" for item in result.occurrences
        ),
        "pattern_detection_summary.json": pretty_json(_pattern_summary(result)),
        "recurring_patterns.jsonl": "".join(
            canonical_json(item.to_dict()) + "\n" for item in result.detection.patterns
        ),
        "pattern_assessments.jsonl": "".join(
            canonical_json(item.to_dict()) + "\n" for item in result.assessments
        ),
        "workflow_candidates.jsonl": "".join(
            canonical_json(item.to_dict()) + "\n" for item in result.workflows
        ),
        "run_summary.json": pretty_json(result.summary()),
    }
    if tuple(rendered) != OUTPUT_FILES:
        raise RuntimeError("corpus discovery output layout drifted")
    return rendered


def _reject_symlink_chain(path: Path) -> None:
    for candidate in (path, *path.parents):
        if candidate.exists() and candidate.is_symlink():
            raise ValueError("input/output paths and existing parents must not be symlinks")


def validate_cli_paths(input_directory: Path, output_directory: Path, repository_root: Path) -> tuple[Path, Path]:
    raw_input = Path(input_directory)
    raw_output = Path(output_directory)
    if not raw_output.is_absolute():
        raise ValueError("output must be an explicit absolute path")
    _reject_symlink_chain(raw_input)
    _reject_symlink_chain(raw_output)
    resolved_input = raw_input.resolve(strict=True)
    resolved_output = raw_output.resolve(strict=False)
    root = repository_root.resolve()
    if not resolved_input.is_dir():
        raise ValueError("input pack must be a directory")
    if resolved_output == root or resolved_output.is_relative_to(root):
        raise ValueError("output must be outside the repository")
    if resolved_output == resolved_input or resolved_output.is_relative_to(resolved_input):
        raise ValueError("output must not equal or be nested in the input pack")
    if resolved_output.exists():
        raise ValueError("output path must not already exist")
    if not resolved_output.parent.is_dir():
        raise ValueError("output parent directory must already exist")
    return resolved_input, resolved_output


def write_outputs_atomically(
    result: CorpusDiscoveryResult,
    input_directory: Path,
    output_directory: Path,
    *,
    repository_root: Path,
) -> tuple[str, ...]:
    _, output = validate_cli_paths(
        input_directory,
        output_directory,
        repository_root,
    )
    temporary = Path(
        tempfile.mkdtemp(prefix=f".{output.name}.tmp-", dir=output.parent)
    )
    try:
        for name, content in rendered_outputs(result).items():
            path = temporary / name
            path.write_text(content, encoding="utf-8")
        os.replace(temporary, output)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return OUTPUT_FILES


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("--lane", required=True)
    run_parser.add_argument("--format", required=True)
    run_parser.add_argument("--input", type=Path, required=True)
    run_parser.add_argument("--output", type=Path, required=True)
    run_parser.add_argument("--approved-for-local-analysis", action="store_true")
    run_parser.add_argument("--approved-at", required=True)
    run_parser.add_argument("--segmentation-version", required=True)
    args = parser.parse_args()
    repository_root = Path(__file__).resolve().parents[2]
    try:
        if args.lane != PUBLIC_LANE:
            raise RuntimeError("corpus discovery CLI accepts only --lane public-fixture")
        if args.format != SUPPORTED_FORMAT:
            raise RuntimeError(f"unsupported public corpus format: {args.format}")
        if not args.approved_for_local_analysis:
            raise RuntimeError("--approved-for-local-analysis is required")
        if not safe_demo_mode_enabled():
            raise RuntimeError("safe_demo_mode must remain enabled")
        input_directory, output_directory = validate_cli_paths(
            args.input, args.output, repository_root
        )
        pack = adapt_public_parser_shaped_pack(input_directory)
        result = run_corpus_discovery(
            pack,
            repository_root=repository_root,
            adapter_version=ADAPTER_VERSION,
            approved_at=args.approved_at,
            segmentation_version=args.segmentation_version,
        )
        files = write_outputs_atomically(
            result,
            input_directory,
            output_directory,
            repository_root=repository_root,
        )
    except (RuntimeError, ValueError, OSError) as error:
        parser.error(str(error))
    print(
        canonical_json(
            {
                "lane": PUBLIC_LANE,
                "result_hash": result.result_hash,
                "output_file_count": len(files),
                "provider_call_performed": False,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
