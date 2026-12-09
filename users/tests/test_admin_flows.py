"""T047: super-admin password reset and deactivation rules."""

import pytest
from django.contrib.sessions.models import Session
from django.test import Client

from audit.models import AuditEntry
from core.exceptions import DomainError
from users.services import can_deactivate, reset_password

pytestmark = pytest.mark.django_db


def test_super_admin_resets_password_and_sessions_end(make_user, superadmin):
    target = make_user()
    other_client = Client()
    other_client.force_login(target)
    assert Session.objects.count() == 1
    reset_password(target, "Br4nd-New!pass", superadmin)
    target.refresh_from_db()
    assert target.check_password("Br4nd-New!pass")
    assert not target.check_password("Passw0rd!x")
    assert Session.objects.count() == 0
    entry = AuditEntry.objects.get(action="PASSWORD_RESET")
    assert "Br4nd" not in str(entry.changes)


def test_only_super_admin_can_reset(make_user):
    manager = make_user(perms=["users.reset_password", "users.change_user"])
    with pytest.raises(DomainError):
        reset_password(make_user(), "Br4nd-New!pass", manager)


def test_reset_view(client, make_user, superadmin):
    target = make_user()
    client.force_login(superadmin)
    url = f"/settings/users/{target.pk}/reset-password/"
    assert client.get(url).status_code == 200
    response = client.post(
        url, {"new_password1": "Br4nd-New!pass", "new_password2": "Br4nd-New!pass"}
    )
    assert response.status_code == 302
    target.refresh_from_db()
    assert target.check_password("Br4nd-New!pass")


def test_reset_view_hidden_from_others(client, make_user):
    client.force_login(make_user(perms=["users.change_user", "users.view_user"]))
    assert client.get(f"/settings/users/{make_user().pk}/reset-password/").status_code == 404


def test_deactivation_blocked_while_owning_open_work(client, make_user, superadmin):
    from crm.models import Lead

    user = make_user()
    Lead.objects.create(
        contact_name="X", source_id="PHONE", service="VISA", owner=user, branch=user.branch
    )
    assert can_deactivate(user) == ["1 open leads"]
    client.force_login(superadmin)
    response = client.post(
        f"/settings/users/{user.pk}/",
        {
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role_id,
            "branch": user.branch.pk,
            "is_active": "",
        },
    )
    assert response.status_code == 200
    user.refresh_from_db()
    assert user.is_active
