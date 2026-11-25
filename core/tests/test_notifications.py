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
