"""T017: data levels and visible_to(user)."""

import pytest
from django.core.exceptions import ValidationError

from core.constants import DataLevel, Module
from customers.models import Customer
from customers.tests.factories import CustomerFactory

pytestmark = pytest.mark.django_db


def build_team(make_user):
    manager = make_user(levels={Module.CUSTOMERS: DataLevel.TEAM}, name="Manager")
    lead = make_user(levels={Module.CUSTOMERS: DataLevel.TEAM}, reports_to=manager, name="Lead")
    exec_ = make_user(levels={Module.CUSTOMERS: DataLevel.OWN}, reports_to=lead, name="Exec")
    outsider = make_user(levels={Module.CUSTOMERS: DataLevel.OWN}, name="Outsider")
    return manager, lead, exec_, outsider


def test_own_team_branch_company(make_user, branch, other_branch):
    manager, lead, exec_, outsider = build_team(make_user)
    c_exec = CustomerFactory(owner=exec_, branch=branch)
    c_lead = CustomerFactory(owner=lead, branch=branch)
    c_out = CustomerFactory(owner=outsider, branch=other_branch)

    assert set(Customer.objects.visible_to(exec_)) == {c_exec}
    assert set(Customer.objects.visible_to(lead)) == {c_exec, c_lead}
    assert set(Customer.objects.visible_to(manager)) == {c_exec, c_lead}

    branch_user = make_user(levels={Module.CUSTOMERS: DataLevel.BRANCH})
    assert set(Customer.objects.visible_to(branch_user)) == {c_exec, c_lead}
    company_user = make_user(levels={Module.CUSTOMERS: DataLevel.COMPANY})
    assert set(Customer.objects.visible_to(company_user)) == {c_exec, c_lead, c_out}


def test_no_scope_row_means_own(make_user):
    user = make_user()
    mine = CustomerFactory(owner=user)
    CustomerFactory()
    assert list(Customer.objects.visible_to(user)) == [mine]


def test_superuser_sees_everything(make_user, superadmin):
    CustomerFactory(owner=make_user())
    assert Customer.objects.visible_to(superadmin).count() == 1


def test_anonymous_sees_nothing():
    from django.contrib.auth.models import AnonymousUser

    CustomerFactory()
    assert Customer.objects.visible_to(AnonymousUser()).count() == 0


def test_reporting_cycle_refused(make_user):
    a = make_user(name="A")
    b = make_user(reports_to=a, name="B")
    profile = a.staff_profile
    profile.reports_to = b
    with pytest.raises(ValidationError):
        profile.save()


def test_out_of_scope_detail_returns_404(client, make_user):
    exec_ = make_user(perms=["customers.view_customer"], levels={Module.CUSTOMERS: DataLevel.OWN})
    other = CustomerFactory(owner=make_user())
    client.force_login(exec_)
    assert client.get(f"/customers/{other.pk}/").status_code == 404
