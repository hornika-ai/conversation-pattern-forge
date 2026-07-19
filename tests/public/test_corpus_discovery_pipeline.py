import hashlib
import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from conversation_pattern_forge.adapters.parser_pack_v14 import read_parser_pack_v14
from conversation_pattern_forge.adapters.parser_pack_v14_normalizer import (
    NORMALIZER_VERSION,
    ParserPackV14Normalizer,
)
from conversation_pattern_forge.adapters.parser_pack_v5 import (
    ADAPTER_VERSION,
    adapt_public_parser_shaped_pack,
)
from conversation_pattern_forge.corpus.models import CorpusPack
from conversation_pattern_forge.corpus_discovery_pipeline import (
    OUTPUT_FILES,
    rendered_outputs,
    run_corpus_discovery,
    validate_cli_paths,
    write_outputs_atomically,
)
from conversation_pattern_forge.atlas.candidates import derive_corpus_wide_candidates


def _pack(root_dir):
    return adapt_public_parser_shaped_pack(
        root_dir / "fixtures/synthetic/parser_pattern_discovery_pack"
    )


def _run(root_dir, pack=None):
    return run_corpus_discovery(
        pack or _pack(root_dir),
        repository_root=root_dir,
        adapter_version=ADAPTER_VERSION,
        approved_at="2026-07-19T00:00:00Z",
        segmentation_version="1.0.0",
    )


def _tree_hashes(path: Path):
    return {
        item.name: hashlib.sha256(item.read_bytes()).hexdigest()
        for item in sorted(path.iterdir())
    }


def _invoke(root_dir, output, *, env=None):
    command = [
        sys.executable,
        "-m",
        "conversation_pattern_forge.corpus_discovery_pipeline",
        "run",
        "--lane",
        "public-fixture",
        "--format",
        "parser-shaped-public/1.0.0",
        "--input",
        "fixtures/synthetic/parser_pattern_discovery_pack",
        "--output",
        str(output),
        "--approved-for-local-analysis",
        "--approved-at",
        "2026-07-19T00:00:00Z",
        "--segmentation-version",
        "1.0.0",
    ]
    effective_env = {**os.environ, "PYTHONPATH": str(root_dir / "src"), **(env or {})}
    return subprocess.run(command, cwd=root_dir, env=effective_env, text=True, capture_output=True)


def test_corpus_wide_pipeline_needs_no_question_and_freezes_every_conversation(root_dir):
    result = _run(root_dir)

    assert result.scan_spec.query_constraints == {
        "discovery_mode": "corpus_wide",
        "question_required": False,
        "question_terms": [],
        "source_class": "synthetic",
        "safe_demo_mode": True,
        "minimum_guided_gestures_for_workflow_signal": 2,
    }
    assert len(result.candidates) == len(result.pack.conversations) == 3
    assert len(result.frozen_slice.records) == 3
    assert len(result.episodes) == len(result.occurrences) == 2
    assert len(result.detection.patterns) == 1
    assert len(result.assessments) == 1
    assert len(result.workflows) == 1
    assert all(cluster.pattern_claimed is False for cluster in result.clusters)
    assert "question" not in json.dumps(result.summary()).lower()


def test_same_inputs_are_object_and_byte_deterministic(root_dir):
    first = _run(root_dir)
    second = _run(root_dir)

    assert first == second
    assert rendered_outputs(first) == rendered_outputs(second)
    assert tuple(rendered_outputs(first)) == OUTPUT_FILES


def test_corpus_wide_candidate_derivation_is_input_order_invariant(root_dir):
    result = _run(root_dir)
    weights = json.loads(
        (root_dir / "configs/scan_weights.v1.json").read_text()
    )["weights"]

    forward = derive_corpus_wide_candidates(
        result.pack.conversations,
        weights,
        scan_spec_hash=result.scan_spec.spec_hash,
    )
    reverse = derive_corpus_wide_candidates(
        tuple(reversed(result.pack.conversations)),
        weights,
        scan_spec_hash=result.scan_spec.spec_hash,
    )

    assert forward == reverse


def test_cli_publishes_exact_closed_layout_and_two_runs_match(root_dir, tmp_path):
    first_output = tmp_path / "first"
    second_output = tmp_path / "second"
    first = _invoke(root_dir, first_output)
    second = _invoke(root_dir, second_output)

    assert first.returncode == second.returncode == 0, first.stderr + second.stderr
    assert tuple(sorted(item.name for item in first_output.iterdir())) == tuple(
        sorted(OUTPUT_FILES)
    )
    assert _tree_hashes(first_output) == _tree_hashes(second_output)
    assert json.loads(first.stdout)["provider_call_performed"] is False


def test_safe_demo_lane_approval_and_output_guards_fail_before_publication(root_dir, tmp_path):
    blocked = _invoke(root_dir, tmp_path / "blocked", env={"SAFE_DEMO_MODE": "0"})
    assert blocked.returncode != 0
    assert not (tmp_path / "blocked").exists()

    output_inside_repo = root_dir / "forbidden-corpus-output"
    blocked_repo = _invoke(root_dir, output_inside_repo)
    assert blocked_repo.returncode != 0
    assert not output_inside_repo.exists()


def test_symlink_chain_guard_is_fail_closed_without_creating_a_symlink(
    root_dir, tmp_path, monkeypatch
):
    output = tmp_path / "output"
    original = Path.is_symlink
    original_exists = Path.exists

    def simulated_symlink(self):
        return self == output or original(self)

    def simulated_exists(self):
        return self == output or original_exists(self)

    monkeypatch.setattr(Path, "is_symlink", simulated_symlink)
    monkeypatch.setattr(Path, "exists", simulated_exists)
    with pytest.raises(ValueError, match="must not be symlinks"):
        validate_cli_paths(
            (root_dir / "fixtures/synthetic/parser_pattern_discovery_pack").resolve(),
            output,
            root_dir,
        )


def test_dangling_output_symlink_is_rejected_without_publication(root_dir, tmp_path):
    output = tmp_path / "output-link"
    target = tmp_path / "absent-target"
    output.symlink_to(target, target_is_directory=True)

    blocked = _invoke(root_dir, output)

    assert blocked.returncode != 0
    assert "must not be symlinks" in blocked.stderr
    assert output.is_symlink()
    assert not target.exists()


def test_failed_publication_leaves_no_final_or_temporary_output(
    root_dir, tmp_path, monkeypatch
):
    result = _run(root_dir)
    output = tmp_path / "failed-output"
    input_directory = (
        root_dir / "fixtures/synthetic/parser_pattern_discovery_pack"
    ).resolve()
    original = Path.write_text
    writes = 0

    def fail_after_first(self, *args, **kwargs):
        nonlocal writes
        writes += 1
        if writes == 2:
            raise OSError("synthetic publication failure")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", fail_after_first)
    with pytest.raises(OSError, match="synthetic publication failure"):
        write_outputs_atomically(
            result,
            input_directory,
            output,
            repository_root=root_dir,
        )

    assert not output.exists()
    assert not list(tmp_path.glob(".failed-output.tmp-*"))


def test_fewer_than_two_distinct_conversations_produces_no_pattern(root_dir):
    pack = _pack(root_dir)
    only_one = replace(
        pack,
        conversations=(replace(pack.conversations[0], position=0),),
        source_hash="sha256:" + "3" * 64,
    )

    result = _run(root_dir, only_one)

    assert result.detection.patterns == ()
    assert result.assessments == ()
    assert result.workflows == ()


def test_pipeline_never_reads_historical_downstream_fixtures(root_dir, monkeypatch):
    pack = _pack(root_dir)
    forbidden = {
        "frozen_evidence_slice.json",
        "episodes.jsonl",
        "comparable_occurrences.jsonl",
        "recurring_patterns.jsonl",
        "pattern_assessments.jsonl",
    }
    original = Path.read_text

    def guarded(self, *args, **kwargs):
        if self.name in forbidden and "fixtures/synthetic" in self.as_posix():
            raise AssertionError(f"historical downstream fixture read: {self.name}")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", guarded)
    result = _run(root_dir, pack)
    assert result.workflows


def test_v14_normalized_public_pack_is_compatible_with_corpus_wide_runner(root_dir):
    raw = read_parser_pack_v14(
        root_dir
        / "contracts/upstream/parser/openai-obsidian-pack-v1.4/synthetic-example/pack"
    )
    pack = ParserPackV14Normalizer().normalize(raw, source_class="synthetic")

    result = run_corpus_discovery(
        pack,
        repository_root=root_dir,
        adapter_version=NORMALIZER_VERSION,
        approved_at="2026-07-19T00:00:00Z",
        segmentation_version="1.0.0",
    )

    assert len(result.frozen_slice.records) == len(pack.conversations)
    assert result.scan_spec.query_constraints["question_required"] is False


def test_tampered_slice_lineage_is_detectable(root_dir):
    result = _run(root_dir)
    changed_record = {**result.frozen_slice.records[0], "source_class": "changed"}
    tampered = replace(
        result.frozen_slice,
        records=(changed_record, *result.frozen_slice.records[1:]),
    )
    assert tampered.verify_hash() is False
