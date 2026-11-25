"""T048 (users part): staff and roles screens."""

import pytest
from django.contrib.auth.models import Permission

from core.constants import DataLevel, Module
from users.models import Role, User

pytestmark = pytest.mark.django_db


def test_user_list_needs_permission(client, make_user):
    client.force_login(make_user())
    assert client.get("/settings/users/").status_code == 404
    client.force_login(make_user(perms=["users.view_user"]))
    response = client.get("/settings/users/")
    assert response.status_code == 200
    assert "includes/settings_list.html" in [t.name for t in response.templates]


def test_create_staff_user(client, make_user, branch):
    admin = make_user(perms=["users.view_user", "users.add_user"])
    role = admin.role
    client.force_login(admin)
    response = client.post(
        "/settings/users/new/",
        {
            "email": "New@Musafir.test",
            "full_name": "New Person",
            "role": role.pk,
            "branch": branch.pk,
            "is_active": "on",
            "password": "Str0ng-pass!x",
        },
    )
    assert response.status_code == 302
    user = User.objects.get(email="new@musafir.test")
    assert user.staff_profile.branch == branch
    assert user.check_password("Str0ng-pass!x")


def test_role_screen_sets_actions_and_levels(client, make_user):
    admin = make_user(perms=["users.change_role", "users.add_role"])
    client.force_login(admin)
    perm = Permission.objects.get(content_type__app_label="customers", codename="view_customer")
    data = {"name": "Visa desk", "discount_limit_percent": "3", "perms_customers": [perm.pk]}
    for module in Module.values:
        data[f"level_{module}"] = DataLevel.BRANCH if module == Module.CUSTOMERS else DataLevel.OWN
    response = client.post("/settings/roles/new/", data)
    assert response.status_code == 302, response.content
    role = Role.objects.get(name="Visa desk")
    assert list(role.group.permissions.all()) == [perm]
    assert role.module_scopes.get(module=Module.CUSTOMERS).data_level == DataLevel.BRANCH


def test_csrf_is_enforced(make_user):
    from django.test import Client

    client = Client(enforce_csrf_checks=True)
    client.force_login(make_user(perms=["users.add_user"]))
    assert client.post("/settings/users/new/", {}).status_code == 403
