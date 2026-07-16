"""Pure compatibility check for a future approved replay capture."""


def capture_matches_contract(capture: dict[str, object], expected: dict[str, object]) -> bool:
    keys = ("input_contract_hash", "prompt_version", "schema_version", "parameters")
    return capture.get("capture_kind") == "captured_openai_replay" and capture.get("approval_status") == "approved_replay" and all(capture.get(key) == expected.get(key) for key in keys)
