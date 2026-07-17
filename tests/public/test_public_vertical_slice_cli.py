from pathlib import Path

import pytest

from conversation_pattern_forge.public_vertical_slice import (
    execute_public_vertical_slice,
    validate_external_output_path,
    write_public_outputs,
)


FIXTURE_RELATIVE = Path("fixtures/synthetic/parser_shaped_public_pack")
QUESTION = "Which conversations compare renderer options and select tools?"


def test_external_output_path_writes_only_bounded_public_artifacts(root_dir: Path, tmp_path: Path):
    result = execute_public_vertical_slice(
        root_dir / FIXTURE_RELATIVE,
        QUESTION,
        repository_root=root_dir,
    )
    output = tmp_path / "public-output"
    names = write_public_outputs(result, output, repository_root=root_dir)

    assert names == tuple(sorted(path.name for path in output.iterdir()))
    assert set(names) == {
        "candidate_clusters.jsonl",
        "conversation_candidates.jsonl",
        "discovery_request.json",
        "drill_down_states.jsonl",
        "lexical_index.json",
        "run_summary.json",
        "scan_run.json",
        "scan_spec.json",
    }


def test_output_inside_repository_is_rejected(root_dir: Path):
    with pytest.raises(ValueError, match="external to the repository"):
        validate_external_output_path(root_dir / "tmp/public-output", root_dir)


def test_output_symlink_is_rejected(root_dir: Path, tmp_path: Path):
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "linked-output"
    link.symlink_to(target, target_is_directory=True)
    with pytest.raises(ValueError, match="must not be symlinks"):
        validate_external_output_path(link, root_dir)


def test_relative_output_is_rejected(root_dir: Path):
    with pytest.raises(ValueError, match="explicit absolute path"):
        validate_external_output_path(Path("relative-output"), root_dir)
