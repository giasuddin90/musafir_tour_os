"""Users pages after the UI polish: role matrix, profile and password screens."""

import re

import pytest
from django.contrib.auth.models import Permission

from core.constants import DataLevel, Module
from users.forms import LEVEL_HINTS, MODULE_APPS, ROLE_AREAS, RoleForm
from users.models import Role

pytestmark = pytest.mark.django_db


# --- role form -------------------------------------------------------------------------------


def test_every_module_sits_in_exactly_one_area():
    modules = [m for _label, mods in ROLE_AREAS for m in mods]
    assert sorted(modules) == sorted(Module.values)
    assert set(MODULE_APPS) == set(Module.values)
    assert set(LEVEL_HINTS) == set(DataLevel.values)


def test_permission_sections_cover_every_checkbox_once():
    form = RoleForm()
    seen: list[str] = []
    levels: list[str] = []
    for area in form.permission_sections():
        for module in area["modules"]:
            levels.append(module["level"].name)
            for group in module["groups"]:
                for row in group["rows"]:
                    seen += [c["widget"].data["value"] for c in row["cells"] if c["widget"]]
                    seen += [s["widget"].data["value"] for s in row["special"]]
    expected = [str(v) for name, _l in form.perm_fields for v, _c in form.fields[name].choices]
    assert sorted(str(v) for v in seen) == sorted(expected)
    assert sorted(levels) == sorted(form.level_fields)


def test_permission_rows_split_standard_and_special_actions():
    form = RoleForm()
    rows = {
        row["name"]: row
        for area in form.permission_sections()
        for module in area["modules"]
        for group in module["groups"]
        for row in group["rows"]
    }
    groups = [
        group["label"]
        for area in form.permission_sections()
        for module in area["modules"]
        for group in module["groups"]
    ]
    assert "CRM" in groups and "Messaging" in groups
    invoice = rows["Invoice"]
    assert all(c["widget"] for c in invoice["cells"])
    assert "Cancel confirmed invoices with nothing paid" in [s["label"] for s in invoice["special"]]


def test_role_page_renders_matrix_with_labelled_checkboxes(client, make_user):
    admin = make_user(perms=["users.change_role", "users.add_role"])
    client.force_login(admin)
    response = client.get("/settings/roles/new/")
    assert response.status_code == 200
    assert "users/settings/role_form.html" in [t.name for t in response.templates]
    html = response.content.decode()
    assert 'data-module="role-matrix"' in html
    assert "css/pages/users.css" in html
    for hint in LEVEL_HINTS.values():
        assert str(hint) in html
    ids = re.findall(r'<input type="checkbox"[^>]*id="([^"]+)"', html)
    assert ids
    for input_id in ids:
        assert f'for="{input_id}"' in html, input_id
    assert html.count('type="radio"') == len(Module.values) * len(DataLevel.values)


def test_role_page_keeps_current_choices(client, make_user):
    admin = make_user(
        perms=["users.change_role", "customers.view_customer"],
        levels={Module.SALES: DataLevel.TEAM},
    )
    client.force_login(admin)
    perm = Permission.objects.get(codename="view_customer")
    html = client.get(f"/settings/roles/{admin.role.pk}/").content.decode()
    assert re.search(rf'value="{perm.pk}"[^>]*checked', html)
    assert re.search(r'name="level_SALES" value="TEAM"[^>]*checked', html)


def test_role_post_round_trip_unchanged(client, make_user):
    admin = make_user(perms=["users.change_role", "users.add_role"])
    client.force_login(admin)
    perm = Permission.objects.get(content_type__app_label="sales", codename="cancel_invoice")
    data = {"name": "Accounts", "discount_limit_percent": "0", "perms_sales": [perm.pk]}
    data.update({f"level_{m}": DataLevel.COMPANY for m in Module.values})
    assert client.post("/settings/roles/new/", data).status_code == 302
    role = Role.objects.get(name="Accounts")
    assert list(role.group.permissions.all()) == [perm]
    assert set(role.module_scopes.values_list("data_level", flat=True)) == {DataLevel.COMPANY}


def test_role_form_errors_show_summary(client, make_user):
    client.force_login(make_user(perms=["users.add_role"]))
    response = client.post("/settings/roles/new/", {"name": ""})
    assert response.status_code == 200
    assert "mf-error-summary" in response.content.decode()


def test_role_page_404_without_permission(client, make_user):
    client.force_login(make_user())
    assert client.get("/settings/roles/new/").status_code == 404


# --- profile and passwords -------------------------------------------------------------------


def test_me_page_shows_account_and_password_link(client, make_user):
    user = make_user(name="Rahim Uddin")
    client.force_login(user)
    response = client.get("/me/")
    assert response.status_code == 200
    html = response.content.decode()
    assert user.email in html
    assert str(user.role) in html
    assert "/me/password/" in html
    assert "css/pages/users.css" in html


def test_me_page_needs_sign_in(client):
    assert client.get("/me/").status_code == 302


def test_password_change_shows_rules_and_autocomplete(client, make_user):
    client.force_login(make_user())
    response = client.get("/me/password/")
    assert response.status_code == 200
    html = response.content.decode()
    assert 'autocomplete="current-password"' in html
    assert html.count('autocomplete="new-password"') == 2
    assert "at least 8 characters" in html


def test_password_change_error_summary(client, make_user):
    client.force_login(make_user())
    response = client.post(
        "/me/password/",
        {"current_password": "wrong", "new_password1": "a", "new_password2": "b"},
    )
    assert response.status_code == 200
    assert "mf-error-summary" in response.content.decode()


def test_reset_password_names_target(client, superadmin, make_user):
    target = make_user(name="Karim Ahmed")
    client.force_login(superadmin)
    response = client.get(f"/settings/users/{target.pk}/reset-password/")
    assert response.status_code == 200
    html = response.content.decode()
    assert "Karim Ahmed" in html
    assert target.email in html
    assert html.count('autocomplete="new-password"') == 2
    assert "at least 8 characters" in html
    assert "btn-danger" not in html


def test_reset_password_404_for_non_superuser(client, make_user):
    client.force_login(make_user(perms=["users.reset_password"]))
    target = make_user()
    assert client.get(f"/settings/users/{target.pk}/reset-password/").status_code == 404
