"""TargetProjection no-write guard."""


class ExternalWriteForbidden(RuntimeError):
    """Raised when a preview path attempts an external write."""


def assert_preview_only(mode: str) -> None:
    if mode != "preview_only":
        raise ExternalWriteForbidden("Promotion Bridge is preview-only in the MVP.")
