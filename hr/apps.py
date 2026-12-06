"""HR & payroll: employees, attendance, leave, advances, sales targets and monthly payroll (Story 9)."""

from django.apps import AppConfig


class HrConfig(AppConfig):
    """HR app configuration."""

    name = "hr"
    verbose_name = "HR & payroll"
