"""Offline third milestone: deterministic RecurringPattern detection."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from conversation_pattern_forge.core.occurrences import ComparableOccurrence
from conversation_pattern_forge.core.patterns import (
    DETECTOR_VERSION,
    SCIKIT_LEARN_VERSION,
    PatternDetectionResult,
    detect_recurring_patterns,
)
from conversation_pattern_forge.privacy.sharing_policy import safe_demo_mode_enabled
from conversation_pattern_forge.serialization import canonical_hash, canonical_json, pretty_json


PATTERN_MILESTONE_VERSION = "recurring-patterns/1.0.0"


@dataclass(frozen=True, slots=True)
class PatternMilestoneResult:
    detection: PatternDetectionResult
    source_occurrence_hash: str
    result_hash: str

    def summary(self) -> dict[str, Any]:
        return {
            "milestone_version": PATTERN_MILESTONE_VERSION,
            "detector_version": DETECTOR_VERSION,
            "scikit_learn_version": SCIKIT_LEARN_VERSION,
            "source_occurrence_hash": self.source_occurrence_hash,
            "detector_input_hash": self.detection.detector_input_hash,
            "eligible_occurrence_ids": list(self.detection.eligible_occurrence_ids),
            "ineligible_occurrences": {
                key: list(value) for key, value in sorted(self.detection.ineligible_reasons.items())
            },
            "pairwise_comparisons": [item.to_dict() for item in self.detection.comparisons],
            "pattern_count": len(self.detection.patterns),
            "pattern_ids": [item.pattern_id for item in self.detection.patterns],
            "pattern_hash": canonical_hash([item.to_dict() for item in self.detection.patterns]),
            "result_hash": self.result_hash,
            "pattern_assessment_status": "out_of_scope_for_pattern_detection_milestone",
        }


def _load_occurrences(path: Path) -> tuple[ComparableOccurrence, ...]:
    return tuple(
        ComparableOccurrence.from_dict(json.loads(line))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    )


def run_pattern_milestone(root: Path) -> PatternMilestoneResult:
    root = root.resolve()
    if not safe_demo_mode_enabled():
        raise RuntimeError("safe_demo_mode must remain enabled for the Public Build Lane")
    occurrences = _load_occurrences(root / "fixtures/synthetic/comparable_occurrences.jsonl")
    source_occurrence_hash = canonical_hash([item.to_dict() for item in occurrences])
    core_summary = json.loads(
        (root / "fixtures/synthetic/core_milestone_summary.json").read_text(encoding="utf-8")
    )
    if source_occurrence_hash != core_summary["occurrence_hash"]:
        raise ValueError("ComparableOccurrence hash mismatch")
    similarity_config = json.loads(
        (root / "configs/pattern_similarity.v1.json").read_text(encoding="utf-8")
    )
    detection_policy = json.loads(
        (root / "configs/detection_policy.v1.json").read_text(encoding="utf-8")
    )
    detection = detect_recurring_patterns(
        occurrences,
        similarity_config=similarity_config,
        detection_policy=detection_policy,
    )
    result_hash = canonical_hash(
        {
            "milestone_version": PATTERN_MILESTONE_VERSION,
            "source_occurrence_hash": source_occurrence_hash,
            "detector_input_hash": detection.detector_input_hash,
            "patterns": [item.to_dict() for item in detection.patterns],
            "comparisons": [item.to_dict() for item in detection.comparisons],
            "ineligible_reasons": detection.ineligible_reasons,
        }
    )
    return PatternMilestoneResult(detection, source_occurrence_hash, result_hash)


def rendered_pattern_outputs(result: PatternMilestoneResult) -> dict[str, str]:
    return {
        "recurring_patterns.jsonl": "".join(
            canonical_json(pattern.to_dict()) + "\n" for pattern in result.detection.patterns
        ),
        "pattern_detection_summary.json": pretty_json(result.summary()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--check-fixtures", action="store_true")
    args = parser.parse_args()
    result = run_pattern_milestone(args.root)
    if args.check_fixtures:
        fixture_dir = args.root / "fixtures/synthetic"
        mismatches = [
            name
            for name, content in rendered_pattern_outputs(result).items()
            if (fixture_dir / name).read_text(encoding="utf-8") != content
        ]
        if mismatches:
            raise SystemExit("deterministic pattern fixture mismatch: " + ", ".join(mismatches))
    print(pretty_json(result.summary()), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
