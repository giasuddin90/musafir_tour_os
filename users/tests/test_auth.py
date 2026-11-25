"""T046: sign-in, lockout, no self-service reset, own password change."""

import pytest
from django.urls import NoReverseMatch, reverse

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
