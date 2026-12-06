"""Reports fixtures."""

import pytest

from sales.tests.conftest import abc, approver, cash, customer, seller  # noqa: F401


@pytest.fixture
def now(time_machine):
    time_machine.move_to("2026-11-24 10:00 +06:00", tick=False)


@pytest.fixture
def manager(make_user):
    from django.contrib.auth.models import Permission

    from core.constants import DataLevel, Module

    user = make_user(
        name="Owner",
        levels={m: DataLevel.COMPANY for m in Module.values},
    )
    perms = Permission.objects.filter(
        content_type__app_label__in=[
            "sales",
            "investments",
            "crm",
            "vendors",
            "finance",
            "operations",
            "customers",
        ]
    )
    user.role.group.permissions.add(*perms)
    return type(user).objects.get(pk=user.pk)
