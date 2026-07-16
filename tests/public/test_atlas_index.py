import json
from pathlib import Path

from conversation_pattern_forge.atlas.index import build_lexical_index, load_synthetic_corpus


ROOT = Path(__file__).resolve().parents[2]


def test_atlas_taxonomy_is_multidimensional_and_has_unmapped():
    taxonomy = json.loads((ROOT / "configs/atlas_taxonomy.v1.json").read_text())
    assert len(taxonomy["dimensions"]) >= 9
    assert "human_intent" in taxonomy["dimensions"]
    assert "unmapped" in taxonomy["work_gestures"]


def test_lexical_index_is_reproducible_and_has_inspectable_postings():
    conversations = load_synthetic_corpus(ROOT / "fixtures/synthetic/corpus_atlas_demo.jsonl")
    first = build_lexical_index(conversations)
    second = build_lexical_index(tuple(reversed(conversations)))

    assert first == second
    assert first.input_hash.startswith("sha256:")
    assert first.index_hash.startswith("sha256:")
    assert first.postings["video"]
    assert all(ref.startswith("syn-conv-") for ref in first.postings["video"])
