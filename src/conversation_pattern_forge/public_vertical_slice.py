"""Question-driven public discovery over supported synthetic Parser pack formats."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from conversation_pattern_forge.adapters.parser_pack_v5 import (
    ADAPTER_VERSION as PARSER_SHAPED_ADAPTER_VERSION,
    adapt_public_parser_shaped_pack,
)
from conversation_pattern_forge.adapters.parser_pack_v14 import (
    ADAPTER_VERSION as PARSER_V14_ADAPTER_VERSION,
    CONTRACT_MANIFEST_SHA256,
    PACK_SCHEMA as PARSER_V14_FORMAT,
    read_parser_pack_v14,
)
from conversation_pattern_forge.adapters.parser_pack_v14_normalizer import (
    NORMALIZER_VERSION as PARSER_V14_NORMALIZER_VERSION,
    ParserPackV14Normalizer,
)
from conversation_pattern_forge.atlas.candidates import (
    ConversationCandidate,
    derive_question_driven_candidates,
)
from conversation_pattern_forge.atlas.clusters import CandidateCluster
from conversation_pattern_forge.atlas.generic_clusters import (
    GENERIC_CLUSTER_POLICY_VERSION,
    cluster_candidates,
)
from conversation_pattern_forge.atlas.index import LexicalIndex, build_lexical_index
from conversation_pattern_forge.atlas.question import (
    QUESTION_COMPILER_VERSION,
    QUESTION_SCORER_VERSION,
    compile_question_terms,
)
from conversation_pattern_forge.atlas.scoring import SCORER_VERSION
from conversation_pattern_forge.atlas.signals import SIGNAL_EXTRACTOR_VERSION
from conversation_pattern_forge.corpus.models import CORPUS_MODEL_VERSION, CorpusPack
from conversation_pattern_forge.discovery.discovery_request import DiscoveryRequest
from conversation_pattern_forge.discovery.drilldown import DrillDownState, inspection_required_state
from conversation_pattern_forge.discovery.scan_run import ScanRun
from conversation_pattern_forge.discovery.scan_spec import ScanSpec
from conversation_pattern_forge.privacy.sharing_policy import safe_demo_mode_enabled
from conversation_pattern_forge.serialization import canonical_hash, canonical_json, pretty_json


SLICE_VERSION = "question-driven-parser-public-slice/1.0.0"
CREATED_AT = "2026-07-17T00:00:00Z"
PUBLIC_LANE = "public-fixture"
PARSER_SHAPED_FORMAT = "parser-shaped-public/1.0.0"
SUPPORTED_PUBLIC_FORMATS = (PARSER_SHAPED_FORMAT, PARSER_V14_FORMAT)
TIE_BREAKER = "score_descending_then_conversation_id_ascending"


@dataclass(frozen=True, slots=True)
class PublicVerticalSliceResult:
    request: DiscoveryRequest
    scan_spec: ScanSpec
    pack: CorpusPack
    lexical_index: LexicalIndex
    candidates: tuple[ConversationCandidate, ...]
    clusters: tuple[CandidateCluster, ...]
    drill_down_states: tuple[DrillDownState, ...]
    scan_run: ScanRun

    def summary(self) -> dict[str, Any]:
        return {
            "slice_version": SLICE_VERSION,
            "lane": PUBLIC_LANE,
            "pack_id": self.pack.pack_id,
            "request_id": self.request.request_id,
            "scan_spec_id": self.scan_spec.scan_spec_id,
            "scan_spec_hash": self.scan_spec.spec_hash,
            "scan_run_id": self.scan_run.scan_run_id,
            "input_hash": self.scan_run.input_hash,
            "result_hash": self.scan_run.result_hash,
            "lexical_index_hash": self.lexical_index.index_hash,
            "candidate_ranking": [
                {
                    "candidate_id": item.candidate_id,
                    "conversation_id": (
                        item.corpus_conversation_id
                        or item.pseudonymous_conversation_id
                    ),
                    "score": item.score,
                    "candidate_hash": item.candidate_hash,
                }
                for item in self.candidates
            ],
            "cluster_hashes": {
                item.cluster_id: item.cluster_hash for item in self.clusters
            },
            "drill_down_statuses": {
                item.drill_down_id: item.status for item in self.drill_down_states
            },
        }


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _require_public_lane(lane: str) -> None:
    if lane != PUBLIC_LANE:
        raise RuntimeError(
            "Private Validation Lane is not ready; input was not opened. "
            "Use --lane public-fixture with the public synthetic fixture."
        )


def _reject_symlink_chain(path: Path) -> None:
    for candidate in (path, *path.parents):
        if candidate.exists() and candidate.is_symlink():
            raise ValueError("output path and its existing parents must not be symlinks")


def validate_external_output_path(output_directory: Path, repository_root: Path) -> Path:
    raw = Path(output_directory)
    if not raw.is_absolute():
        raise ValueError("output directory must be an explicit absolute path")
    _reject_symlink_chain(raw)
    resolved_output = raw.resolve(strict=False)
    resolved_root = repository_root.resolve()
    if resolved_output == resolved_root or resolved_output.is_relative_to(resolved_root):
        raise ValueError("output directory must be external to the repository")
    if resolved_output.exists() and not resolved_output.is_dir():
        raise ValueError("output destination must be a directory")
    return resolved_output


def compile_request_and_spec(
    question: str,
    pack: CorpusPack,
    *,
    taxonomy: dict[str, Any],
    weights_config: dict[str, Any],
) -> tuple[DiscoveryRequest, ScanSpec]:
    terms = compile_question_terms(question)
    seed = {
        "question": question.strip(),
        "terms": list(terms),
        "pack_source_hash": pack.source_hash,
        "taxonomy_version": taxonomy["version"],
        "weights_version": weights_config["version"],
        "compiler_version": QUESTION_COMPILER_VERSION,
    }
    suffix = canonical_hash(seed).removeprefix("sha256:")[:16]
    scan_spec_id = f"scan-spec-{suffix}"
    request = DiscoveryRequest(
        request_id=f"discovery-{suffix}",
        version=1,
        request_kind="discover",
        human_request=question.strip(),
        created_at=CREATED_AT,
        scan_spec_id=scan_spec_id,
        compiled_by="synthetic_fixture",
    )
    spec = ScanSpec(
        scan_spec_id=scan_spec_id,
        version="1.0.0",
        dimensions=tuple(taxonomy["dimensions"]),
        weights_version=weights_config["version"],
        taxonomy_version=taxonomy["version"],
        query_constraints={
            "question_terms": list(terms),
            "question_compiler_version": QUESTION_COMPILER_VERSION,
            "question_scorer_version": QUESTION_SCORER_VERSION,
            "source_class": pack.source_class,
            "safe_demo_mode": True,
            "minimum_guided_gestures_for_workflow_signal": 2,
        },
    )
    return request, spec


def execute_public_vertical_slice(
    input_directory: Path,
    question: str,
    *,
    repository_root: Path,
    lane: str = PUBLIC_LANE,
    pack_format: str = PARSER_SHAPED_FORMAT,
) -> PublicVerticalSliceResult:
    """Execute in memory. The lane guard runs before any input access."""
    _require_public_lane(lane)
    if not safe_demo_mode_enabled():
        raise RuntimeError("safe_demo_mode must remain enabled for the Public Build Lane")
    if pack_format == PARSER_SHAPED_FORMAT:
        pack = adapt_public_parser_shaped_pack(input_directory)
        adapter_version = PARSER_SHAPED_ADAPTER_VERSION
        normalizer_version: str | None = None
    elif pack_format == PARSER_V14_FORMAT:
        raw_pack = read_parser_pack_v14(input_directory)
        pack = ParserPackV14Normalizer().normalize(raw_pack, source_class="synthetic")
        adapter_version = PARSER_V14_ADAPTER_VERSION
        normalizer_version = PARSER_V14_NORMALIZER_VERSION
    else:
        raise ValueError(f"unsupported public pack format: {pack_format}")
    return execute_public_vertical_slice_from_pack(
        pack,
        question,
        repository_root=repository_root,
        adapter_version=adapter_version,
        normalizer_version=normalizer_version,
    )


def execute_public_vertical_slice_from_pack(
    pack: CorpusPack,
    question: str,
    *,
    repository_root: Path,
    adapter_version: str,
    normalizer_version: str | None,
) -> PublicVerticalSliceResult:
    """Run the canonical public Atlas over an already validated corpus pack."""
    if not safe_demo_mode_enabled():
        raise RuntimeError("safe_demo_mode must remain enabled for the Public Build Lane")
    if pack.source_class != "synthetic":
        raise RuntimeError("the public Atlas runner accepts only synthetic corpus packs")
    root = repository_root.resolve()
    taxonomy = _load_json(root / "configs/atlas_taxonomy.v1.json")
    weights_config = _load_json(root / "configs/scan_weights.v1.json")
    request, spec = compile_request_and_spec(
        question,
        pack,
        taxonomy=taxonomy,
        weights_config=weights_config,
    )
    lexical_index = build_lexical_index(pack.conversations)
    candidates = derive_question_driven_candidates(
        pack.conversations,
        weights_config["weights"],
        question_terms=tuple(spec.query_constraints["question_terms"]),
        scan_spec_hash=spec.spec_hash,
    )
    clusters = cluster_candidates(
        candidates,
        policy_version=GENERIC_CLUSTER_POLICY_VERSION,
        tie_breaker=TIE_BREAKER,
    )
    drill_down_states = tuple(
        inspection_required_state(cluster, tie_breaker=TIE_BREAKER) for cluster in clusters
    )
    result_payload = {
        "request": request.to_dict(),
        "scan_spec": spec.to_dict(),
        "lexical_index": lexical_index.to_dict(),
        "candidates": [item.to_dict() for item in candidates],
        "clusters": [item.to_dict() for item in clusters],
        "drill_down_states": [item.to_dict() for item in drill_down_states],
    }
    result_hash = canonical_hash(result_payload)
    scan_run = ScanRun(
        scan_run_id=f"scan-run-{result_hash.removeprefix('sha256:')[:16]}",
        scan_spec_id=spec.scan_spec_id,
        pack_id=pack.pack_id,
        adapter_version=adapter_version,
        index_version=lexical_index.index_version,
        counts={
            "conversations": len(pack.conversations),
            "messages": pack.message_count,
            "candidates": len(candidates),
            "clusters": len(clusters),
        },
        input_hash=pack.source_hash,
        result_hash=result_hash,
        source_class=pack.source_class,
        safe_demo_mode=True,
        versions={
            "slice": SLICE_VERSION,
            "corpus_model": CORPUS_MODEL_VERSION,
            "adapter": adapter_version,
            "scan_spec": spec.version,
            "taxonomy": taxonomy["version"],
            "weights": weights_config["version"],
            "question_compiler": QUESTION_COMPILER_VERSION,
            "question_scorer": QUESTION_SCORER_VERSION,
            "signal_extractor": SIGNAL_EXTRACTOR_VERSION,
            "candidate_scorer": SCORER_VERSION,
            "cluster_policy": GENERIC_CLUSTER_POLICY_VERSION,
            "index": lexical_index.index_version,
            **(
                {
                    "normalizer": normalizer_version,
                    "upstream_contract_manifest": CONTRACT_MANIFEST_SHA256,
                }
                if normalizer_version is not None
                else {}
            ),
        },
        hashes={
            "source_pack": pack.source_hash,
            "corpus": pack.content_hash,
            "scan_spec": spec.spec_hash,
            "lexical_index": lexical_index.index_hash,
            "candidates": canonical_hash([item.to_dict() for item in candidates]),
            "clusters": canonical_hash([item.to_dict() for item in clusters]),
            "drill_down_states": canonical_hash(
                [item.to_dict() for item in drill_down_states]
            ),
        },
        weights={
            **weights_config["weights"],
            "question_relevance_per_term": 1.25,
        },
        thresholds={"minimum_guided_gestures_for_workflow_signal": 2},
        tie_breakers=(TIE_BREAKER, "cluster_score_descending_then_cluster_id_ascending"),
        candidate_ids=tuple(item.candidate_id for item in candidates),
        cluster_ids=tuple(item.cluster_id for item in clusters),
    )
    return PublicVerticalSliceResult(
        request=request,
        scan_spec=spec,
        pack=pack,
        lexical_index=lexical_index,
        candidates=candidates,
        clusters=clusters,
        drill_down_states=drill_down_states,
        scan_run=scan_run,
    )


def rendered_outputs(result: PublicVerticalSliceResult) -> dict[str, str]:
    return {
        "discovery_request.json": pretty_json(result.request.to_dict()),
        "scan_spec.json": pretty_json(result.scan_spec.to_dict()),
        "scan_run.json": pretty_json(result.scan_run.to_dict()),
        "lexical_index.json": pretty_json(result.lexical_index.to_dict()),
        "conversation_candidates.jsonl": "".join(
            canonical_json(item.to_dict()) + "\n" for item in result.candidates
        ),
        "candidate_clusters.jsonl": "".join(
            canonical_json(item.to_dict()) + "\n" for item in result.clusters
        ),
        "drill_down_states.jsonl": "".join(
            canonical_json(item.to_dict()) + "\n" for item in result.drill_down_states
        ),
        "run_summary.json": pretty_json(result.summary()),
    }


def write_public_outputs(
    result: PublicVerticalSliceResult,
    output_directory: Path,
    *,
    repository_root: Path,
) -> tuple[str, ...]:
    output = validate_external_output_path(output_directory, repository_root)
    if output.exists() and any(output.iterdir()):
        raise ValueError("output directory must be absent or empty")
    output.mkdir(parents=True, exist_ok=True)
    rendered = rendered_outputs(result)
    for name, content in rendered.items():
        (output / name).write_text(content, encoding="utf-8")
    return tuple(sorted(rendered))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lane", required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument(
        "--format",
        choices=SUPPORTED_PUBLIC_FORMATS,
        default=PARSER_SHAPED_FORMAT,
    )
    parser.add_argument("--question", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repository_root = Path(__file__).resolve().parents[2]
    try:
        _require_public_lane(args.lane)
        output = validate_external_output_path(args.output, repository_root)
        result = execute_public_vertical_slice(
            args.input,
            args.question,
            repository_root=repository_root,
            lane=args.lane,
            pack_format=args.format,
        )
        files = write_public_outputs(result, output, repository_root=repository_root)
    except (RuntimeError, ValueError) as error:
        parser.error(str(error))
    print(
        canonical_json(
            {
                "lane": PUBLIC_LANE,
                "scan_run_id": result.scan_run.scan_run_id,
                "result_hash": result.scan_run.result_hash,
                "output_files": list(files),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
