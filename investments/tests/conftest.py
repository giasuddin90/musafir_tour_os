"""Investments fixtures."""

import datetime as dt

import pytest


@pytest.fixture
def now(time_machine):
    time_machine.move_to("2026-11-24 10:00 +06:00", tick=False)


@pytest.fixture
def owner(make_user):
    from django.contrib.auth.models import Permission

    user = make_user(name="Owner Rahman")
    user.role.group.permissions.add(
        *Permission.objects.filter(content_type__app_label__in=["investments", "finance"])
    )
    return type(user).objects.get(pk=user.pk)


@pytest.fixture
def bank(db):
    from finance.tests.factories import MoneyAccountFactory

    return MoneyAccountFactory(kind="BANK", name="City Bank current")


@pytest.fixture
def profit(monkeypatch):
    """Pin the P&L net profit used by distributions."""
    from decimal import Decimal

    holder = {"value": Decimal("1000000")}
    monkeypatch.setattr("finance.reports.company_net_profit", lambda start, end: holder["value"])
    return holder


@pytest.fixture
def portal_user(make_user):
    return make_user(name="Anwar Hossain")


@pytest.fixture
def q3():
    return dt.date(2026, 7, 1), dt.date(2026, 9, 30)
