"""Core routes: health, robots.txt, noindex header, logo, notifications page, home (Constitution IX)."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

pytestmark = pytest.mark.django_db


def test_healthz_and_robots(client):
    assert client.get("/healthz").json() == {"db": "ok", "redis": "ok"}
    robots = client.get("/robots.txt")
    assert robots.content == b"User-agent: *\nDisallow: /\n"
    assert robots["X-Robots-Tag"].startswith("noindex")


def test_every_page_is_noindex(client, make_user):
    client.force_login(make_user())
    response = client.get("/")
    assert response["X-Robots-Tag"].startswith("noindex")
    assert b'<meta name="robots" content="noindex, nofollow">' in response.content
    assert client.get("/notifications/").status_code == 200


def test_company_logo(client):
    from company.models import CompanyProfile

    assert client.get("/branding/logo/").status_code == 404
    profile = CompanyProfile.load()
    profile.logo = SimpleUploadedFile("logo.png", b"\x89PNG\r\n\x1a\n" + b"0" * 20)
    profile.save()
    assert client.get("/branding/logo/").status_code == 200


def test_mark_all_read(client, make_user):
    from core.services import notify

    user = make_user()
    notify(user, "LEAD_ASSIGNED", "x")
    client.force_login(user)
    assert (
        client.post("/api/notifications/read-all/", HTTP_ACCEPT="application/json").json()["count"]
        == 1
    )
    assert client.post("/api/notifications/read-all/").status_code == 302
