"""Dashboard home page: figure tiles, the "Needs attention" list and today's follow-ups."""

import datetime as dt
from decimal import Decimal
from urllib.parse import urlsplit

import pytest
import time_machine
from django.urls import resolve, reverse

from core.constants import DataLevel, Module
from core.dashboard import dashboard_context
from crm.models import FollowUp, Lead

pytestmark = pytest.mark.django_db
DHAKA = dt.timezone(dt.timedelta(hours=6))
# Thursday 10 Dec 2026, 10:00 in Dhaka.
NOW = dt.datetime(2026, 12, 10, 10, 0, tzinfo=DHAKA)
CRM = ["crm.view_lead", "crm.view_followup"]


def make_lead(owner, branch, **extra):
    return Lead.objects.create(
        contact_name="Rahim", source_id="PHONE", service="VISA", owner=owner, branch=branch, **extra
    )


def keys(items):
    return [item["key"] for item in items]


@time_machine.travel(NOW, tick=False)
def test_owner_gets_figures_in_order_and_an_empty_attention_list(client, superadmin):
    context = dashboard_context(superadmin)
    figures = context["figures"]
    assert keys(figures) == [
        "receivable",
        "net_profit",
        "open_leads",
        "open_visa_cases",
        "present_today",
    ]
    assert [f["key"] for f in figures if f["focal"]] == ["receivable"]
    assert context["attention"] == [] and context["attention_checked"] is True
    for item in figures:
        resolve(urlsplit(item["url"]).path)  # every tile links to a named route

    client.force_login(superadmin)
    response = client.get("/")
    html = response.content.decode()
    assert response.templates[0].name == "core/home.html"
    assert "Nothing needs attention" in html
    assert "css/pages/dashboard.css" in html
    assert "· live" not in html
    # Modules: a long group (Settings) shows its first links and folds the rest behind a toggle.
    assert html.count('class="dash-modules__more"') == 1
    assert 'href="/settings/audit/"' in html  # folded links are still in the page


@time_machine.travel(NOW, tick=False)
def test_attention_lists_only_items_above_zero(client, make_user, branch):
    user = make_user(perms=CRM, levels={Module.CRM: DataLevel.OWN})
    lead = make_lead(user, branch)
    FollowUp.objects.create(lead=lead, due_at=NOW - dt.timedelta(days=2), assigned_to=user)

    context = dashboard_context(user)
    assert keys(context["attention"]) == ["overdue_follow_ups", "new_leads"]
    for item in context["attention"]:
        assert item["value"] == 1
        resolve(urlsplit(item["url"]).path)
    assert keys(context["figures"]) == ["open_leads"]
    assert str(context["figures"][0]["note"]) == "1 new"

    client.force_login(user)
    html = client.get("/").content.decode()
    assert "Receivable" not in html and "৳" not in html
    assert "08 Dec 2026, 10:00" in html  # the overdue follow-up, with its date


@time_machine.travel(NOW, tick=False)
def test_follow_up_items_need_the_follow_up_permission(make_user, branch):
    user = make_user(perms=["crm.view_lead"], levels={Module.CRM: DataLevel.OWN})
    lead = make_lead(user, branch, stage="CONTACTED")
    FollowUp.objects.create(lead=lead, due_at=NOW - dt.timedelta(hours=1), assigned_to=user)

    context = dashboard_context(user)
    assert context["attention"] == [] and context["attention_checked"] is True
    assert "follow_ups" not in context


@time_machine.travel(NOW, tick=False)
def test_mark_done_is_a_post_form_for_staff_who_may_change_follow_ups(client, make_user, branch):
    viewer = make_user(perms=CRM, levels={Module.CRM: DataLevel.OWN})
    editor = make_user(perms=[*CRM, "crm.change_followup"], levels={Module.CRM: DataLevel.OWN})
    for user in (viewer, editor):
        FollowUp.objects.create(
            lead=make_lead(user, branch), due_at=NOW + dt.timedelta(hours=2), assigned_to=user
        )

    client.force_login(viewer)
    assert "/done/" not in client.get("/").content.decode()

    client.force_login(editor)
    html = client.get("/").content.decode()
    done_url = reverse("crm:followup-done", args=[FollowUp.objects.get(assigned_to=editor).pk])
    assert f'method="post" action="{done_url}"' in html
    response = client.post(done_url, {"next": "/"})
    assert response.status_code == 302 and response["Location"] == "/"
    assert FollowUp.objects.get(assigned_to=editor).status == "DONE"


@time_machine.travel(NOW, tick=False)
def test_a_loss_is_labelled_in_words(client, superadmin, monkeypatch):
    import finance.services

    monkeypatch.setattr(
        finance.services,
        "dashboard_counts",
        lambda user, today: [
            {
                "key": "net_profit",
                "label": "Net profit this month",
                "value": Decimal("-100"),
                "url": reverse("finance:profit-loss"),
                "money": True,
            }
        ],
    )
    client.force_login(superadmin)
    html = client.get("/").content.decode()
    assert "Net loss this month" in html and "dash-tile--loss" in html
