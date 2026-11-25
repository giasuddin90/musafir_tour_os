"""Audit trail app (FR-005)."""

from django.apps import AppConfig


class AuditConfig(AppConfig):
    """Wires the sign-in signal handlers."""

    name = "audit"

    def ready(self) -> None:
        """Connect auth signals."""
        from audit import signals  # noqa: F401
