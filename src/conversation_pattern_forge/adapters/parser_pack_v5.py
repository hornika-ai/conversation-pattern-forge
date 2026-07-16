"""V5 adapter boundary declaration.

The functional adapter is not implemented in the scaffold. It must emit only a
validated FrozenEvidenceSlice and must never modify the source pack.
"""

ADAPTER_CONTRACT_VERSION = "1.0.0"
SOURCE_MUTATION_ALLOWED = False


def adapt_private_pack(*_args: object, **_kwargs: object) -> None:
    raise NotImplementedError("The private V5 adapter is outside scaffold scope.")
