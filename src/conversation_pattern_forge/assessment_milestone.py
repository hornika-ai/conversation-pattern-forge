"""Offline fourth milestone: deterministic VersionedPatternAssessment proposals."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from conversation_pattern_forge.core.assessment import (
    ASSESSOR_VERSION,
    VersionedPatternAssessment,
    assess_pattern,
)
from conversation_pattern_forge.core.occurrences import ComparableOccurrence
from conversation_pattern_forge.core.patterns import RecurringPattern
from conversation_pattern_forge.privacy.sharing_policy import safe_demo_mode_enabled
from conversation_pattern_forge.serialization import canonical_hash, canonical_json, pretty_json


ASSESSMENT_MILESTONE_VERSION = "pattern-assessments/1.0.0"


@dataclass(frozen=True, slots=True)
class AssessmentMilestoneResult:
    assessments: tuple[VersionedPatternAssessment, ...]
    source_pattern_hash: str
    result_hash: str

    def summary(self) -> dict[str, Any]:
        return {
            "milestone_version": ASSESSMENT_MILESTONE_VERSION,
            "assessor_version": ASSESSOR_VERSION,
            "source_pattern_hash": self.source_pattern_hash,
            "assessment_count": len(self.assessments),
            "assessment_ids": [item.assessment_id for item in self.assessments],
            "primary_routes": {
                item.assessment_id: item.primary_route for item in self.assessments
            },
            "providers": {
                item.assessment_id: item.provider for item in self.assessments
            },
            "assessment_hash": canonical_hash(
                [item.to_dict() for item in self.assessments]
            ),
            "result_hash": self.result_hash,
            "provider_call_performed": False,
            "human_review_status": "not_started",
            "workflow_candidate_status": "not_implemented",
        }


def _load_jsonl(path: Path) -> tuple[dict[str, Any], ...]:
    return tuple(
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    )


def run_assessment_milestone(root: Path) -> AssessmentMilestoneResult:
    root = root.resolve()
    if not safe_demo_mode_enabled():
        raise RuntimeError("safe_demo_mode must remain enabled for the Public Build Lane")
    pattern_values = _load_jsonl(root / "fixtures/synthetic/recurring_patterns.jsonl")
    patterns = tuple(RecurringPattern(**value) for value in pattern_values)
    source_pattern_hash = canonical_hash([item.to_dict() for item in patterns])
    pattern_summary = json.loads(
        (root / "fixtures/synthetic/pattern_detection_summary.json").read_text(
            encoding="utf-8"
        )
    )
    if source_pattern_hash != pattern_summary["pattern_hash"]:
        raise ValueError("RecurringPattern hash mismatch")
    occurrence_values = _load_jsonl(
        root / "fixtures/synthetic/comparable_occurrences.jsonl"
    )
    occurrences = tuple(
        ComparableOccurrence.from_dict(value) for value in occurrence_values
    )
    occurrences_by_id = {item.occurrence_id: item for item in occurrences}
    rules = json.loads(
        (root / "configs/assessment_rules.v1.json").read_text(encoding="utf-8")
    )
    assessments = tuple(
        assess_pattern(pattern, occurrences_by_id, rules=rules)
        for pattern in sorted(patterns, key=lambda item: item.pattern_id)
    )
    result_hash = canonical_hash(
        {
            "milestone_version": ASSESSMENT_MILESTONE_VERSION,
            "source_pattern_hash": source_pattern_hash,
            "assessment_rules": rules,
            "assessments": [item.to_dict() for item in assessments],
        }
    )
    return AssessmentMilestoneResult(assessments, source_pattern_hash, result_hash)


def rendered_assessment_outputs(result: AssessmentMilestoneResult) -> dict[str, str]:
    return {
        "pattern_assessments.jsonl": "".join(
            canonical_json(item.to_dict()) + "\n" for item in result.assessments
        ),
        "assessment_milestone_summary.json": pretty_json(result.summary()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--check-fixtures", action="store_true")
    args = parser.parse_args()
    result = run_assessment_milestone(args.root)
    if args.check_fixtures:
        fixture_dir = args.root / "fixtures/synthetic"
        mismatches = [
            name
            for name, content in rendered_assessment_outputs(result).items()
            if (fixture_dir / name).read_text(encoding="utf-8") != content
        ]
        if mismatches:
            raise SystemExit(
                "deterministic assessment fixture mismatch: " + ", ".join(mismatches)
            )
    print(pretty_json(result.summary()), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
