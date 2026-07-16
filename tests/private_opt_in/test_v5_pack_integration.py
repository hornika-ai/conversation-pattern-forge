import os
from pathlib import Path

import pytest


pytestmark = pytest.mark.private_pack


def _private_pack_enabled() -> bool:
    return os.environ.get("RUN_PRIVATE_PACK_TESTS") == "1" and bool(os.environ.get("PRIVATE_PARSER_PACK_PATH"))


def _unique_jsonl(pack: Path, name: str) -> Path:
    matches = [path for path in pack.rglob(name) if path.is_file()]
    if len(matches) != 1:
        pytest.skip(f"Expected exactly one {name} in the external pack; found {len(matches)}")
    return matches[0]


@pytest.mark.skipif(not _private_pack_enabled(), reason="Private pack lane is disabled by default")
def test_private_v5_expected_aggregate_counts_only():
    pack = Path(os.environ["PRIVATE_PARSER_PACK_PATH"]).expanduser().resolve()
    assert pack.is_dir()
    conversations = _unique_jsonl(pack, "conversations.jsonl")
    messages = _unique_jsonl(pack, "messages.jsonl")
    conversation_count = sum(1 for line in conversations.open(encoding="utf-8") if line.strip())
    message_count = sum(1 for line in messages.open(encoding="utf-8") if line.strip())
    assert conversation_count == 2004
    assert message_count == 89101
