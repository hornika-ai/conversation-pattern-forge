"""Non-executable live-provider scaffold.

No SDK is imported and no credential is inspected. A later authorized phase
must implement preflight and must pass the payload approval gate first.
"""

LIVE_PROVIDER_IMPLEMENTED = False


def run_live_assessment(*_args: object, **_kwargs: object) -> None:
    raise NotImplementedError("openai_live is not implemented by the scaffold.")
