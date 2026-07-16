"""Offline second milestone: FrozenEvidenceSlice to Episodes and occurrences."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from conversation_pattern_forge.core.episodes import EPISODE_EXTRACTOR_VERSION, Episode, extract_episodes
from conversation_pattern_forge.core.occurrences import NORMALIZATION_VERSION, ComparableOccurrence, normalize_episodes
from conversation_pattern_forge.privacy.frozen_slice import FrozenEvidenceSlice
from conversation_pattern_forge.privacy.sharing_policy import safe_demo_mode_enabled
from conversation_pattern_forge.serialization import canonical_hash, canonical_json, pretty_json


CORE_MILESTONE_VERSION = "episodes-and-occurrences/1.0.0"


@dataclass(frozen=True, slots=True)
class CoreMilestoneResult:
    frozen_slice: FrozenEvidenceSlice
    episodes: tuple[Episode, ...]
    occurrences: tuple[ComparableOccurrence, ...]
    result_hash: str

    def summary(self) -> dict[str, Any]:
        source_conversations = {
            record["pseudonymous_conversation_id"] for record in self.frozen_slice.records
        }
        episode_conversations = {episode.pseudonymous_conversation_id for episode in self.episodes}
        return {
            "milestone_version": CORE_MILESTONE_VERSION,
            "frozen_slice_id": self.frozen_slice.slice_id,
            "frozen_slice_hash": self.frozen_slice.slice_hash,
            "episode_extractor_version": EPISODE_EXTRACTOR_VERSION,
            "normalization_version": NORMALIZATION_VERSION,
            "source_conversation_count": len(source_conversations),
            "episode_count": len(self.episodes),
            "occurrence_count": len(self.occurrences),
            "context_only_conversation_ids": sorted(source_conversations - episode_conversations),
            "episode_hash": canonical_hash([episode.to_dict() for episode in self.episodes]),
            "occurrence_hash": canonical_hash([occurrence.to_dict() for occurrence in self.occurrences]),
            "result_hash": self.result_hash,
            "pattern_detection_status": "out_of_scope_for_core_milestone",
        }


def run_core_milestone(root: Path) -> CoreMilestoneResult:
    root = root.resolve()
    if not safe_demo_mode_enabled():
        raise RuntimeError("safe_demo_mode must remain enabled for the Public Build Lane")
    slice_value = json.loads(
        (root / "fixtures/synthetic/frozen_evidence_slice.json").read_text(encoding="utf-8")
    )
    frozen_slice = FrozenEvidenceSlice.from_dict(slice_value)
    if not frozen_slice.verify_hash():
        raise ValueError("FrozenEvidenceSlice hash mismatch")
    segmentation = json.loads(
        (root / "configs/segmentation_rules.v1.json").read_text(encoding="utf-8")
    )
    if segmentation["llm_segmentation_allowed"] or not segmentation["requires_resolvable_message_bounds"]:
        raise ValueError("second milestone requires deterministic resolvable message bounds")
    episodes = extract_episodes(frozen_slice, segmentation_version=segmentation["version"])
    occurrences = normalize_episodes(episodes)
    result_hash = canonical_hash(
        {
            "milestone_version": CORE_MILESTONE_VERSION,
            "frozen_slice_hash": frozen_slice.slice_hash,
            "segmentation_version": segmentation["version"],
            "episode_extractor_version": EPISODE_EXTRACTOR_VERSION,
            "normalization_version": NORMALIZATION_VERSION,
            "episodes": [episode.to_dict() for episode in episodes],
            "occurrences": [occurrence.to_dict() for occurrence in occurrences],
        }
    )
    return CoreMilestoneResult(frozen_slice, episodes, occurrences, result_hash)


def rendered_core_outputs(result: CoreMilestoneResult) -> dict[str, str]:
    return {
        "episodes.jsonl": "".join(canonical_json(episode.to_dict()) + "\n" for episode in result.episodes),
        "comparable_occurrences.jsonl": "".join(
            canonical_json(occurrence.to_dict()) + "\n" for occurrence in result.occurrences
        ),
        "core_milestone_summary.json": pretty_json(result.summary()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--check-fixtures", action="store_true")
    args = parser.parse_args()
    result = run_core_milestone(args.root)
    if args.check_fixtures:
        fixture_dir = args.root / "fixtures/synthetic"
        mismatches = [
            name
            for name, content in rendered_core_outputs(result).items()
            if (fixture_dir / name).read_text(encoding="utf-8") != content
        ]
        if mismatches:
            raise SystemExit("deterministic core fixture mismatch: " + ", ".join(mismatches))
    print(pretty_json(result.summary()), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
