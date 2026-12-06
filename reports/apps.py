"""Reports (Story 8, FR-069/FR-070): standard business reports with filters and Excel / PDF export."""

from django.apps import AppConfig


class ReportsConfig(AppConfig):
    """Reports app configuration (no models: every report reads live data)."""

    name = "reports"
    verbose_name = "Reports"
