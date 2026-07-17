"""Builders for temporary, entirely synthetic Parser V1.4 public packs."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any


SNAPSHOT_RELATIVE = Path(
    "contracts/upstream/parser/openai-obsidian-pack-v1.4/synthetic-example/pack"
)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(json.dumps(item, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n" for item in records),
        encoding="utf-8",
    )


def build_extended_pack(root_dir: Path, destination: Path) -> Path:
    """Copy the official example and add contract-valid branch/nullable edge cases."""
    shutil.copytree(root_dir / SNAPSHOT_RELATIVE, destination)
    evidence = destination / "90_Evidence"
    conversations = read_jsonl(evidence / "conversations.jsonl")
    messages = read_jsonl(evidence / "messages.jsonl")

    by_node = {item["node_id"]: item for item in messages}
    by_node["alpha-node-user"]["text"] = (
        "Create an alpha motion plan, draft a prompt, and deliver the output."
    )
    by_node["alpha-node-user"]["child_ids"].append("alpha-node-tool-branch")
    by_node["beta-node-user"]["text"] = (
        "Compare beta renderer options, configure duration settings, and select a tool."
    )
    by_node["beta-node-assistant"]["author_role"] = None
    by_node["beta-node-assistant"]["content_type"] = None
    by_node["beta-node-assistant"]["text"] = (
        "Create, generate, and deliver are not human intent from a null role."
    )
    messages.append(
        {
            "author_role": "tool-observation",
            "channel": None,
            "child_ids": [],
            "citations": [],
            "code_blocks": [],
            "content_references": [],
            "content_type": "synthetic/custom",
            "context_citations": [],
            "conversation_id": "contract-conversation-alpha",
            "create_time": None,
            "default_model_slug": None,
            "end_turn": None,
            "message_id": None,
            "model_slug": None,
            "node_id": "alpha-node-tool-branch",
            "non_text_parts": [{"kind": "synthetic-opaque-part", "value": 7}],
            "parent_id": "alpha-node-user",
            "raw_metadata": {"synthetic_open_field": {"nested": True}},
            "safe_urls": [],
            "status": None,
            "text": "",
            "update_time": None,
        }
    )
    for conversation in conversations:
        if conversation["conversation_id"] == "contract-conversation-alpha":
            conversation["message_count"] = 3
    # Physical order is deliberately unrelated to canonical node order.
    write_jsonl(evidence / "conversations.jsonl", list(reversed(conversations)))
    write_jsonl(evidence / "messages.jsonl", list(reversed(messages)))
    return destination
