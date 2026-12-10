"""Staff and role settings pages: rows, wording, form sections and query counts."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

pytestmark = pytest.mark.django_db


def _queries(client, url) -> int:
    with CaptureQueriesContext(connection) as ctx:
        client.get(url)
    return len(ctx.captured_queries)


def test_staff_list_rows(client, superadmin, make_user, other_branch):
    rahim = make_user(name="Rahim Khan", user_branch=other_branch)
    rahim.staff_profile.designation = "Senior consultant"
    rahim.staff_profile.save()
    nadia = make_user(name="Nadia Akter")
    nadia.is_active = False
    nadia.save()
    client.force_login(superadmin)
    response = client.get("/settings/users/")
    assert "users/settings/_staff_rows.html" in [t.name for t in response.templates]
    html = response.content.decode()
    assert ">RK</span>" in html
    assert rahim.email in html
    assert "Senior consultant" in html
    assert "Chattogram" in html
    assert "mf-avatar--muted" in html
    assert "mf-status--inactive" in html
    assert "Add staff member" in html
    assert "Everyone who signs in." in html
    assert 'placeholder="Name or email"' in html


def test_staff_list_without_add_permission_hides_the_button(client, make_user):
    client.force_login(make_user(perms=["users.view_user"]))
    html = client.get("/settings/users/").content.decode()
    assert "Add staff member" not in html


def test_staff_list_query_count_does_not_grow(client, superadmin, make_user):
    client.force_login(superadmin)
    make_user()
    before = _queries(client, "/settings/users/")
    for _ in range(4):
        make_user()
    assert _queries(client, "/settings/users/") == before


def test_new_staff_form_sections_and_wording(client, superadmin):
    client.force_login(superadmin)
    response = client.get("/settings/users/new/")
    names = [t.name for t in response.templates]
    assert "users/settings/_staff_fields.html" in names
    assert "users/settings/_staff_help.html" in names
    form = response.context["form"]
    assert form.fields["is_active"].label == "Active"
    assert form.fields["mobile"].widget.attrs["inputmode"] == "tel"
    html = response.content.decode()
    for heading in ("Person", "Role and branch", "Sign-in"):
        assert f">{heading}</h2>" in html
    assert 'name="password"' in html
    assert "How staff access works" in html
    assert "Add staff member" in html


def test_edit_staff_form_has_no_password_and_offers_reset_to_super_admin(
    client, superadmin, make_user
):
    target = make_user(name="Rahim Khan")
    client.force_login(superadmin)
    html = client.get(f"/settings/users/{target.pk}/").content.decode()
    assert 'name="password"' not in html
    assert f"/settings/users/{target.pk}/reset-password/" in html
    assert "Save changes" in html


def test_role_list_rows(client, superadmin, make_user):
    seller = make_user(name="Rahim Khan", discount_limit="12.5")
    left = make_user(name="Nadia Akter")
    left.role = seller.role
    left.is_active = False
    left.save()
    seller.role.is_system = True
    seller.role.save()
    client.force_login(superadmin)
    response = client.get("/settings/roles/")
    assert "users/settings/_role_rows.html" in [t.name for t in response.templates]
    html = response.content.decode()
    assert "System role" in html
    assert "Custom role" in html
    assert "12.50%" in html
    assert "No discount" in html
    assert 'data-label="Active staff">1</td>' in html
    assert "Add role" in html
    assert "A role decides" in html


def test_role_list_query_count_does_not_grow(client, superadmin, make_user):
    client.force_login(superadmin)
    make_user()
    before = _queries(client, "/settings/roles/")
    for _ in range(4):
        make_user()
    assert _queries(client, "/settings/roles/") == before
