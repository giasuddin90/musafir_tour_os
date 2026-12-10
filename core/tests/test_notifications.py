"""T023: notifications."""

import pytest

from core.models import Notification
from core.services import notify

pytestmark = pytest.mark.django_db


def test_dedupe_while_unread(make_user):
    user = make_user()
    assert notify(user, "LEAD_ASSIGNED", "A", "/leads/", "lead:1") is not None
    assert notify(user, "LEAD_ASSIGNED", "A", "/leads/", "lead:1") is None
    Notification.objects.filter(user=user).update(is_read=True)
    assert notify(user, "LEAD_ASSIGNED", "A", "/leads/", "lead:1") is not None


def test_json_endpoint_and_mark_read(client, make_user):
    user = make_user()
    n = notify(user, "LEAD_ASSIGNED", "Lead for you", "/leads/")
    client.force_login(user)
    data = client.get("/api/notifications/?unread=1").json()
    assert data["unread_count"] == 1
    assert data["results"][0]["text"] == "Lead for you"
    response = client.post(f"/api/notifications/{n.pk}/read/", HTTP_ACCEPT="application/json")
    assert response.json() == {"ok": True}
    assert client.get("/api/notifications/").json()["unread_count"] == 0


def test_other_users_notification_is_404(client, make_user):
    n = notify(make_user(), "LEAD_ASSIGNED", "x")
    client.force_login(make_user())
    assert client.post(f"/api/notifications/{n.pk}/read/").status_code == 404


def test_notification_page_unread_filter_and_count(client, make_user):
    user = make_user()
    notify(user, "LEAD_ASSIGNED", "Unread one", "/leads/")
    read = notify(user, "INVOICE_OVERDUE", "Read one", "")
    Notification.objects.filter(pk=read.pk).update(is_read=True)
    client.force_login(user)
    response = client.get("/notifications/")
    assert response.context["unread_count"] == 1
    html = response.content.decode()
    assert "Unread one" in html and "Read one" in html
    assert "bi-person-plus" in html
    unread = client.get("/notifications/?unread=1").content.decode()
    assert "Unread one" in unread and "Read one" not in unread


def test_notification_page_empty_states(client, make_user):
    client.force_login(make_user())
    assert "No notifications yet" in client.get("/notifications/").content.decode()
    html = client.get("/notifications/?unread=1").content.decode()
    assert "You have read everything" in html
    assert "Mark all read" not in html


def test_kind_icon_filter():
    from core.templatetags.core_tags import kind_icon

    assert kind_icon("INVOICE_OVERDUE") == "receipt"
    assert kind_icon("UNKNOWN") == "bell"
