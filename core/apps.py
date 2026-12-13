"""Shared code app (Constitution I)."""

from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Configuration for the shared `core` app."""

    name = "core"
    verbose_name = "Core"

    def ready(self) -> None:
        """Register the core system checks."""
        from core import checks  # noqa: F401
