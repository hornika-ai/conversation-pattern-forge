"""Synthetic provider marker that never claims OpenAI provenance."""


def provenance_label() -> str:
    return "Synthetic fixture — not an OpenAI response"
