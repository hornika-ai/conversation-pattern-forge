import json
import shutil
import subprocess
import sys
from pathlib import Path

from conversation_pattern_forge.discovery.evidence_resolver import resolve_evidence_ref
from conversation_pattern_forge.public_vertical_slice import (
    PARSER_V14_FORMAT,
    execute_public_vertical_slice,
    rendered_outputs,
)
from tests.public.parser_v14_fixture import build_extended_pack, read_jsonl, write_jsonl


ALPHA_QUESTION = "alpha motion draft prompt deliver output"
BETA_QUESTION = "beta renderer compare configure duration select tool"
EXPECTED_OUTPUTS = {
    "discovery_request.json",
    "scan_spec.json",
    "lexical_index.json",
    "conversation_candidates.jsonl",
    "candidate_clusters.jsonl",
    "drill_down_states.jsonl",
    "scan_run.json",
    "run_summary.json",
}


def _run(root_dir: Path, pack: Path, question: str):
    return execute_public_vertical_slice(
        pack,
        question,
        repository_root=root_dir,
        pack_format=PARSER_V14_FORMAT,
    )


def _ranking(result) -> list[tuple[str, float]]:
    return [(item.corpus_conversation_id, item.score) for item in result.candidates]


def test_v14_slice_is_deterministic_and_questions_change_exact_ranking(
    root_dir: Path, tmp_path: Path
):
    pack = build_extended_pack(root_dir, tmp_path / "pack")
    first = _run(root_dir, pack, ALPHA_QUESTION)
    repeat = _run(root_dir, pack, ALPHA_QUESTION)
    beta = _run(root_dir, pack, BETA_QUESTION)

    assert first == repeat
    assert rendered_outputs(first) == rendered_outputs(repeat)
    assert _ranking(first) == [
        ("corpus-conversation-73809f5a4896df4e0331", 19.5),
        ("corpus-conversation-86866d8e589f4a6e50ff", 10.0),
    ]
    assert _ranking(beta) == [
        ("corpus-conversation-86866d8e589f4a6e50ff", 18.75),
        ("corpus-conversation-73809f5a4896df4e0331", 12.0),
    ]
    assert first.scan_run.input_hash == beta.scan_run.input_hash
    assert first.scan_run.result_hash != beta.scan_run.result_hash
    assert first.scan_run.versions["normalizer"] == "parser-pack-v14-normalizer/1.2.0"
    assert first.scan_run.adapter_version == "parser-pack-v14-reader/1.3.0"


def test_non_message_surface_branch_refs_are_opaque_in_scan_outputs(
    root_dir: Path, tmp_path: Path
):
    pack = build_extended_pack(root_dir, tmp_path / "opaque-branch-pack")
    messages_path = pack / "90_Evidence/messages.jsonl"
    messages = read_jsonl(messages_path)
    source_targets = (
        "synthetic-structural-like-target",
        "synthetic-absent-target",
    )
    for message in messages:
        if message["node_id"] == "alpha-node-user":
            message["parent_id"] = source_targets[0]
            message["child_ids"].append(source_targets[1])
    write_jsonl(messages_path, messages)

    first = _run(root_dir, pack, ALPHA_QUESTION)
    repeat = _run(root_dir, pack, ALPHA_QUESTION)
    assert first == repeat
    assert rendered_outputs(first) == rendered_outputs(repeat)
    assert first.scan_run.input_hash == repeat.scan_run.input_hash
    assert first.scan_run.result_hash == repeat.scan_run.result_hash

    alpha = next(
        conversation
        for conversation in first.pack.conversations
        if conversation.source_identity.conversation_id == "contract-conversation-alpha"
    )
    user = next(
        message
        for message in alpha.messages
        if message.source_identity.node_id == "alpha-node-user"
    )
    assert user.parent_id.startswith("corpus-mapping-node-ref-")
    assert user.child_ids[-1].startswith("corpus-mapping-node-ref-")
    assert user.parent_id != user.child_ids[-1]
    assert len(first.pack.conversations) == 2
    assert first.pack.message_count == 5

    public_output = json.dumps(rendered_outputs(first), sort_keys=True)
    normalized_messages = json.dumps(
        [conversation.to_dict() for conversation in first.pack.conversations],
        sort_keys=True,
    )
    for source_target in source_targets:
        assert source_target not in public_output
        assert source_target not in normalized_messages
    for source_node_id in (
        "alpha-node-user",
        "alpha-node-assistant",
        "alpha-node-tool-branch",
    ):
        assert source_node_id not in public_output
        assert source_node_id not in normalized_messages


def test_all_v14_evidence_refs_resolve_branches_without_marking_inspection(
    root_dir: Path, tmp_path: Path
):
    result = _run(
        root_dir,
        build_extended_pack(root_dir, tmp_path / "pack"),
        ALPHA_QUESTION,
    )
    assert all(candidate.evidence_refs for candidate in result.candidates)
    for candidate in result.candidates:
        assert candidate.identity_kind == "corpus_identity_not_pseudonymous"
        assert candidate.corpus_conversation_id == candidate.pseudonymous_conversation_id
        for evidence_ref in candidate.evidence_refs:
            resolved = resolve_evidence_ref(result.pack, evidence_ref)
            assert resolved.evidence_ref == evidence_ref
    branch = next(
        message
        for conversation in result.pack.conversations
        for message in conversation.messages
        if message.source_identity.message_id is None
    )
    assert resolve_evidence_ref(result.pack, branch.evidence_ref) is branch
    for state in result.drill_down_states:
        assert state.status == "inspection_required"
        assert state.inspected_candidate_ids == ()
        assert state.selected_candidate_id is None


def test_opaque_evidence_and_source_identities_are_not_indexed_or_rendered(
    root_dir: Path, tmp_path: Path
):
    result = _run(
        root_dir,
        build_extended_pack(root_dir, tmp_path / "pack"),
        ALPHA_QUESTION,
    )
    rendered = json.dumps(rendered_outputs(result), sort_keys=True)
    assert "synthetic_open_field" not in rendered
    assert "synthetic-opaque-part" not in rendered
    assert "contract-conversation-alpha" not in rendered
    assert "contract-conversation-beta" not in rendered
    assert "Synthetic alpha" not in rendered
    assert all("synthetic_open_field" not in term for term in result.lexical_index.postings)


def test_modifying_one_synthetic_message_changes_derived_hashes_and_results(
    root_dir: Path, tmp_path: Path
):
    original_pack = build_extended_pack(root_dir, tmp_path / "original")
    changed_pack = tmp_path / "changed"
    shutil.copytree(original_pack, changed_pack)
    messages_path = changed_pack / "90_Evidence/messages.jsonl"
    messages = read_jsonl(messages_path)
    for message in messages:
        if message["node_id"] == "alpha-node-user":
            message["text"] = "Create a synthetic epsilon note."
    write_jsonl(messages_path, messages)

    original = _run(root_dir, original_pack, ALPHA_QUESTION)
    changed = _run(root_dir, changed_pack, ALPHA_QUESTION)
    assert original.pack.source_hash != changed.pack.source_hash
    assert original.pack.content_hash != changed.pack.content_hash
    assert original.lexical_index.index_hash != changed.lexical_index.index_hash
    assert original.scan_run.result_hash != changed.scan_run.result_hash
    assert _ranking(original) != _ranking(changed)


def test_changing_navigation_home_does_not_change_evidence_or_derived_hashes(
    root_dir: Path, tmp_path: Path
):
    original_pack = build_extended_pack(root_dir, tmp_path / "original-home")
    changed_pack = tmp_path / "changed-home"
    shutil.copytree(original_pack, changed_pack)
    home = changed_pack / "00_Home.md"
    home.write_text("# Different synthetic navigation only\n", encoding="utf-8")

    original = _run(root_dir, original_pack, ALPHA_QUESTION)
    changed = _run(root_dir, changed_pack, ALPHA_QUESTION)
    assert original.pack.source_hash == changed.pack.source_hash
    assert original.pack.content_hash == changed.pack.content_hash
    assert original.scan_run.hashes == changed.scan_run.hashes
    assert rendered_outputs(original) == rendered_outputs(changed)


def test_v14_cli_writes_only_eight_authorized_public_artifacts(
    root_dir: Path, tmp_path: Path
):
    pack = build_extended_pack(root_dir, tmp_path / "pack")
    output = tmp_path / "external-output"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "conversation_pattern_forge.public_vertical_slice",
            "--lane",
            "public-fixture",
            "--format",
            PARSER_V14_FORMAT,
            "--input",
            str(pack),
            "--question",
            ALPHA_QUESTION,
            "--output",
            str(output),
        ],
        cwd=root_dir,
        env={"PYTHONPATH": "src"},
        text=True,
        capture_output=True,
        check=True,
    )
    assert set(path.name for path in output.iterdir()) == EXPECTED_OUTPUTS
    assert set(json.loads(completed.stdout)["output_files"]) == EXPECTED_OUTPUTS
    forbidden = ("approval", "frozen", "episode", "occurrence", "pattern", "workflow", "skill", "provider")
    assert all(not any(term in name.lower() for term in forbidden) for name in EXPECTED_OUTPUTS)
