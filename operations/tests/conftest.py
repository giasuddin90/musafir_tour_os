"""Operations fixtures: an operations officer, seeded checklists and a fixed clock."""

import pytest

from sales.tests.conftest import abc, approver, cash, customer, seller  # noqa: F401


@pytest.fixture
def now(time_machine):
    time_machine.move_to("2026-11-24 10:00 +06:00", tick=False)


@pytest.fixture
def checklists(db):
    import io

    from operations.seed import seed

    seed({"demo": False}, io.StringIO())


@pytest.fixture
def officer(make_user, seller):  # noqa: F811
    from django.contrib.auth.models import Permission

    from core.constants import DataLevel, Module

    user = make_user(
        name="Imran Operations", levels={Module.OPERATIONS: DataLevel.COMPANY}, reports_to=seller
    )
    user.role.group.permissions.add(
        *Permission.objects.filter(content_type__app_label="operations")
    )
    return type(user).objects.get(pk=user.pk)
