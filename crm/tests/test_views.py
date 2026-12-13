"""T065: lead views and CRM/customer JSON contracts."""

import datetime as dt

import pytest
from django.utils import timezone

from core.constants import DataLevel, Module
from crm.models import FollowUp, Lead, LossReason
from customers.tests.factories import CustomerFactory

pytestmark = pytest.mark.django_db
PERMS = [
    "crm.view_lead",
    "crm.add_lead",
    "crm.change_lead",
    "crm.view_followup",
    "crm.add_followup",
    "crm.change_followup",
    "customers.add_customer",
    "customers.view_customer",
]


@pytest.fixture
def exec_(make_user):
    return make_user(
        perms=PERMS, levels={Module.CRM: DataLevel.OWN, Module.CUSTOMERS: DataLevel.OWN}
    )


def test_manual_lead_links_existing_customer(client, exec_):
    existing = CustomerFactory(primary_phone="01711222333", owner=exec_)
    client.force_login(exec_)
    response = client.post(
        "/leads/new/",
        {
            "contact_name": "Walk in",
            "contact_phone": "+880 1711-222333",
            "source": "WALK_IN",
            "service": "VISA",
        },
    )
    assert response.status_code == 302
    lead = Lead.objects.get()
    assert lead.customer == existing and lead.owner == exec_


def test_manual_lead_by_a_user_without_a_staff_profile(client):
    from users.tests.factories import UserFactory

    owner = UserFactory(is_superuser=True, is_staff=True, staff_profile=None)
    client.force_login(owner)
    response = client.post(
        "/leads/new/",
        {
            "contact_name": "Ritu",
            "contact_phone": "+8801700000077",
            "source": "PHONE",
            "service": "VISA",
        },
    )
    assert response.status_code == 302
    lead = Lead.objects.get()
    assert lead.owner == owner and lead.customer.name == "Ritu"


def test_list_board_detail_and_filters(client, exec_):
    client.force_login(exec_)
    lead = Lead.objects.create(
        contact_name="Rahim",
        source_id="PHONE",
        service="VISA",
        owner=exec_,
        score="HOT",
    )
    Lead.objects.create(
        contact_name="Zebulon",
        source_id="PHONE",
        service="VISA",
        owner=exec_,
        score="COLD",
    )
    html = client.get("/leads/?score=HOT").content.decode()
    assert "Rahim" in html and "Zebulon" not in html
    assert client.get("/leads/board/").status_code == 200
    assert client.get(f"/leads/{lead.pk}/").status_code == 200


def test_lead_move_json(client, exec_):
    client.force_login(exec_)
    lead = Lead.objects.create(contact_name="R", source_id="PHONE", service="VISA", owner=exec_)
    bad = client.post(
        f"/leads/{lead.pk}/move/", {"to_stage": "LOST"}, content_type="application/json"
    )
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "LOSS_REASON_REQUIRED"
    reason = LossReason.objects.create(name="Price")
    ok = client.post(
        f"/leads/{lead.pk}/move/",
        {"to_stage": "LOST", "loss_reason_id": reason.pk},
        content_type="application/json",
    )
    assert ok.json()["lead"]["stage"] == "LOST"
    reopen = client.post(
        f"/leads/{lead.pk}/move/", {"to_stage": "NEW"}, content_type="application/json"
    )
    assert reopen.status_code == 403 and reopen.json()["error"]["code"] == "REOPEN_NOT_ALLOWED"


def test_lead_move_plain_form_without_js(client, exec_):
    client.force_login(exec_)
    lead = Lead.objects.create(contact_name="R", source_id="PHONE", service="VISA", owner=exec_)
    client.post(f"/leads/{lead.pk}/stage/", {"to_stage": "QUALIFIED"})
    lead.refresh_from_db()
    assert lead.stage == "QUALIFIED"


def test_lead_score_json(client, exec_):
    client.force_login(exec_)
    lead = Lead.objects.create(contact_name="R", source_id="PHONE", service="VISA", owner=exec_)
    assert client.post(
        f"/leads/{lead.pk}/score/", {"score": "HOT"}, content_type="application/json"
    ).json() == {"ok": True, "score": "HOT"}


def test_out_of_scope_lead_404(client, exec_, make_user):
    other = Lead.objects.create(
        contact_name="R", source_id="PHONE", service="VISA", owner=make_user()
    )
    client.force_login(exec_)
    assert client.get(f"/leads/{other.pk}/").status_code == 404
    assert (
        client.post(
            f"/leads/{other.pk}/move/", {"to_stage": "WON"}, content_type="application/json"
        ).status_code
        == 404
    )


def test_customer_search_and_duplicate_check(client, exec_):
    CustomerFactory(name="Rahman Family", primary_phone="01712345678", owner=exec_)
    client.force_login(exec_)
    results = client.get("/api/customers/search/?q=rahman").json()["results"]
    assert results[0]["name"] == "Rahman Family"
    dup = client.get("/api/customers/duplicate-check/?phone=01712345678").json()
    assert dup["matches"][0]["matched_on"] == "phone" and dup["conflict"] is False


def test_follow_up_create_and_done(client, exec_):
    client.force_login(exec_)
    lead = Lead.objects.create(contact_name="R", source_id="PHONE", service="VISA", owner=exec_)
    tomorrow = timezone.localdate() + dt.timedelta(days=1)
    response = client.post(
        "/follow-ups/new/",
        {
            "lead": lead.pk,
            "due_date": tomorrow.isoformat(),
            "due_time": "15:00",
            "channel": "CALL",
            "note": "call back",
        },
    )
    assert response.status_code == 302
    follow_up = lead.follow_ups.get()
    assert client.get("/follow-ups/").status_code == 200
    client.post(f"/follow-ups/{follow_up.pk}/done/", {"outcome": "Spoke"})
    follow_up.refresh_from_db()
    assert follow_up.status == "DONE"


# `next` values that point to another host (or look like they do).
OUTSIDE_NEXT = ["https://evil.example/", "//evil.example/", "/\\evil.example/"]


@pytest.fixture
def manager(make_user):
    return make_user(
        perms=[*PERMS, "crm.assign_lead"],
        levels={Module.CRM: DataLevel.OWN, Module.CUSTOMERS: DataLevel.OWN},
    )


def form_posts(user):
    """(url, data, fallback) for every CRM form post that goes back to `next`."""
    lead = Lead.objects.create(contact_name="R", source_id="PHONE", service="VISA", owner=user)
    follow_up = FollowUp.objects.create(lead=lead, due_at=timezone.now(), assigned_to=user)
    detail = f"/leads/{lead.pk}/"
    return [
        (f"/leads/{lead.pk}/stage/", {"to_stage": "QUALIFIED"}, detail),
        (f"/leads/{lead.pk}/assign/", {"user": user.pk}, detail),
        (f"/leads/{lead.pk}/score/set/", {"score": "HOT"}, detail),
        (f"/follow-ups/{follow_up.pk}/done/", {"outcome": "Spoke"}, "/follow-ups/"),
    ]


@pytest.mark.parametrize("target", OUTSIDE_NEXT)
def test_form_posts_ignore_next_outside_the_site(client, manager, target):
    client.force_login(manager)
    for url, data, fallback in form_posts(manager):
        response = client.post(url, {**data, "next": target})
        assert response.status_code == 302, url
        assert response["Location"] == fallback, url


def test_form_posts_follow_local_next(client, manager):
    client.force_login(manager)
    for url, data, _fallback in form_posts(manager):
        for target in ("/", "/leads/?lead=1"):
            response = client.post(url, {**data, "next": target})
            assert response["Location"] == target, url
