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
    # The sidebar holds every module; the page offers a short row of quick actions instead.
    assert "dash-modules" not in html
    assert 'aria-label="Quick actions"' in html
    # Nothing needs attention: the shared empty state, in the "all clear" tone.
    assert "mf-empty mf-empty--success" in html


@time_machine.travel(NOW, tick=False)
def test_figures_carry_an_icon_and_only_the_focal_one_is_tinted(superadmin):
    figures = dashboard_context(superadmin)["figures"]
    assert all(f["icon"] for f in figures)
    assert {f["key"]: f["tone"] for f in figures} == {
        "receivable": "accent",
        "net_profit": "",
        "open_leads": "",
        "open_visa_cases": "",
        "present_today": "",
    }


@time_machine.travel(NOW, tick=False)
def test_quick_actions_for_the_owner_open_real_pages(client, superadmin):
    actions = dashboard_context(superadmin)["quick_actions"]
    assert [a["url"] for a in actions] == [
        reverse("sales:invoice-new"),
        reverse("customers:new"),
        reverse("finance:expense-new"),
        reverse("operations:bookings"),
        reverse("operations:calendar"),
        reverse("operations:case-list"),
    ]
    client.force_login(superadmin)
    for action in actions:
        assert client.get(action["url"]).status_code == 200, action["url"]


def test_each_quick_action_needs_the_same_permission_as_its_page():
    from core.dashboard import QUICK_ACTIONS

    for _label, url_name, _icon, perm in QUICK_ACTIONS:
        view = resolve(reverse(url_name)).func.view_class
        assert perm in view().get_permission_required(), url_name


@time_machine.travel(NOW, tick=False)
def test_quick_actions_hide_without_permission(client, make_user):
    user = make_user(perms=[*CRM, "customers.add_customer"], levels={Module.CRM: DataLevel.OWN})
    assert [a["url"] for a in dashboard_context(user)["quick_actions"]] == [
        reverse("customers:new")
    ]

    nobody = make_user(perms=CRM, levels={Module.CRM: DataLevel.OWN})
    assert dashboard_context(nobody)["quick_actions"] == []
    client.force_login(nobody)
    assert 'aria-label="Quick actions"' not in client.get("/").content.decode()


@time_machine.travel(NOW, tick=False)
def test_pipeline_rows_show_each_stage_share_and_shade_by_progress(make_user, branch):
    user = make_user(perms=["crm.view_lead"], levels={Module.CRM: DataLevel.OWN})
    for stage in ("NEW", "NEW", "NEW", "FOLLOW_UP"):
        make_lead(user, branch, stage=stage)

    pipeline = dashboard_context(user)["pipeline"]
    rows = {row["label"]: row for row in pipeline["rows"]}
    assert pipeline["total"] == 4
    assert (rows["New"]["share"], rows["Follow-up / negotiation"]["share"]) == (75, 25)
    assert rows["Contacted"]["share"] == 0
    # Early stages are pale grey, later ones darker ink, the last open stage orange.
    assert [row["shade"] for row in pipeline["rows"]] == [
        "soft",
        "soft",
        "mid",
        "mid",
        "ink",
        "accent",
    ]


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
    assert "mf-stat__icon--danger" in html
