"""T046: sign-in, lockout, no self-service reset, own password change."""

import pytest
from django.urls import NoReverseMatch, reverse
from pytest_django.asserts import assertTemplateUsed

pytestmark = pytest.mark.django_db


def test_sign_in_with_email_case_insensitive(client, make_user):
    user = make_user()
    response = client.post(
        "/auth/sign-in/", {"email": user.email.upper(), "password": "Passw0rd!x"}
    )
    assert response.status_code == 302
    assert client.get("/").status_code == 200


def test_wrong_password_shows_error(client, make_user):
    user = make_user()
    response = client.post("/auth/sign-in/", {"email": user.email, "password": "nope"})
    assert response.status_code == 200
    assert b"not correct" in response.content


def test_ten_failures_lock_for_fifteen_minutes(client, make_user, time_machine):
    user = make_user()
    time_machine.move_to("2026-11-24 10:00 +06:00")
    for _ in range(10):
        client.post("/auth/sign-in/", {"email": user.email, "password": "bad"})
    response = client.post("/auth/sign-in/", {"email": user.email, "password": "Passw0rd!x"})
    assert b"locked" in response.content
    assert "_auth_user_id" not in client.session
    time_machine.move_to("2026-11-24 10:16 +06:00")
    response = client.post("/auth/sign-in/", {"email": user.email, "password": "Passw0rd!x"})
    assert response.status_code == 302


def test_no_forgot_password_route(client):
    assert client.get("/auth/password-reset/").status_code == 404
    with pytest.raises(NoReverseMatch):
        reverse("password_reset")


def test_change_own_password_needs_current(client, make_user):
    user = make_user()
    client.force_login(user)
    bad = client.post(
        "/me/password/",
        {"current_password": "x", "new_password1": "N3w-Secret!x", "new_password2": "N3w-Secret!x"},
    )
    assert bad.status_code == 200
    good = client.post(
        "/me/password/",
        {
            "current_password": "Passw0rd!x",
            "new_password1": "N3w-Secret!x",
            "new_password2": "N3w-Secret!x",
        },
    )
    assert good.status_code == 302
    user.refresh_from_db()
    assert user.check_password("N3w-Secret!x")


def test_me_page_updates_name(client, make_user):
    user = make_user()
    client.force_login(user)
    client.post("/me/", {"full_name": "New Name", "mobile": "01711000000"})
    user.refresh_from_db()
    assert user.full_name == "New Name"


def test_pages_require_sign_in(client):
    response = client.get("/")
    assert response.status_code == 302
    assert "/auth/sign-in/" in response["Location"]


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        ("2026-11-24 05:00 +06:00", "Good morning"),
        ("2026-11-24 11:59 +06:00", "Good morning"),
        ("2026-11-24 12:00 +06:00", "Good afternoon"),
        ("2026-11-24 17:00 +06:00", "Good evening"),
        ("2026-11-24 23:30 +06:00", "Good evening"),
        ("2026-11-24 03:00 +06:00", "Good evening"),
    ],
)
def test_greeting_follows_dhaka_time(time_machine, moment, expected):
    from users.services import sign_in_greeting

    time_machine.move_to(moment)
    assert sign_in_greeting() == expected


def test_sign_in_page_renders_enhanced_form(client, time_machine):
    time_machine.move_to("2026-11-24 09:00 +06:00")
    response = client.get("/auth/sign-in/")
    assert response.status_code == 200
    assertTemplateUsed(response, "users/sign_in.html")
    html = response.content.decode()
    assert "Good morning" in html
    assert 'data-module="sign-in"' in html
    assert 'data-module="cursor-glow"' in html
    assert "data-password-toggle" in html
    assert 'autocomplete="current-password"' in html
    assert "autofocus" not in html  # staff pick the field they fill first
    assert "logo/musafir-logo.png" in html
    assert "img/musafir-emblem-dark.png" in html
    assert "css/pages/auth.css" in html
    assert 'placeholder="Enter your email"' in html
    assert 'placeholder="Enter your password"' in html


def test_signed_in_user_is_sent_home(client, make_user):
    client.force_login(make_user())
    response = client.get("/auth/sign-in/")
    assert response.status_code == 302
