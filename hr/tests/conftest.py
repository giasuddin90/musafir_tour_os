"""HR fixtures: an HR officer, employees, leave types and a fixed 'today' (Tue 24 Nov 2026, 10:00 Dhaka)."""

from datetime import date
from decimal import Decimal

import pytest

from sales.tests.conftest import abc, cash, customer, seller  # noqa: F401

HR_VIEW_ONLY = [
    "hr.view_employee",
    "hr.view_attendancerecord",
    "hr.view_leaverequest",
]


@pytest.fixture
def now(time_machine):
    time_machine.move_to("2026-11-24 10:00 +06:00", tick=False)
    return date(2026, 11, 24)


@pytest.fixture
def hr_officer(make_user):
    from django.contrib.auth.models import Permission

    user = make_user(name="Lima HR")
    user.role.group.permissions.add(*Permission.objects.filter(content_type__app_label="hr"))
    user.role.group.permissions.add(Permission.objects.get(codename="view_expense"))
    return type(user).objects.get(pk=user.pk)


@pytest.fixture
def make_employee(branch):
    from hr.models import Employee

    counter = {"n": 0}

    def _make(name="Imran Hossain", **extra):
        counter["n"] += 1
        data = {
            "code": f"MT-{counter['n']:03d}",
            "full_name": name,
            "designation": "Sales Executive",
            "branch": branch,
            "joined_on": date(2025, 1, 1),
            "basic_salary": Decimal("30000"),
            "allowances": Decimal("6000"),
        }
        data.update(extra)
        return Employee.objects.create(**data)

    return _make


@pytest.fixture
def leave_types(db):
    from hr.models import LeaveType

    return {
        "annual": LeaveType.objects.create(name="Annual leave", days_per_year=5),
        "casual": LeaveType.objects.create(name="Casual leave", days_per_year=10),
        "unpaid": LeaveType.objects.create(name="Unpaid leave", days_per_year=0, is_paid=False),
    }


@pytest.fixture
def salaries(db):
    from finance.models import ExpenseCategory

    return ExpenseCategory.objects.create(name="Salaries & wages")


@pytest.fixture
def bank(db):
    from finance.tests.factories import MoneyAccountFactory

    return MoneyAccountFactory(kind="BANK", name="DBBL current")
