"""Operations pages in the expense page style: figure cards that filter, filter bar, directory
rows, details card beside the activity, and the case edit form."""

import datetime as dt

import pytest
from django.urls import reverse
from django.utils import timezone

from core.constants import DataLevel, Module
from operations import services
from operations.models import ServiceCase
from sales.tests.factories import make_invoice

from .test_services import held_line, schengen_line

pytestmark = pytest.mark.django_db


def _visa_case(customer, seller):
    inv = make_invoice(customer, seller, [schengen_line()])
    return ServiceCase.objects.get(invoice_line__invoice=inv)


def test_case_list_figures_filter_bar_and_directory(
    client, now, checklists, customer, seller, officer
):
    case = _visa_case(customer, seller)
    client.force_login(officer)
    body = client.get(reverse("operations:case-list")).content.decode()
    assert "ven-kpis" in body and "ven-filterbar" in body and "ops-case-dir" in body
    assert f'data-href="/cases/{case.pk}/"' in body
    assert f'href="/cases/{case.pk}/edit/"' in body  # row menu
    assert "Clear all" not in body and "mf-chips" not in body
    filtered = client.get(reverse("operations:case-list"), {"q": "x"}).content.decode()
    assert "Clear all" in filtered and "No cases match these filters" in filtered


def test_case_list_cards_filter_like_their_counts(
    client, now, checklists, customer, seller, officer
):
    case = _visa_case(customer, seller)  # the seeded checklist leaves mandatory documents open
    client.force_login(officer)
    url = reverse("operations:case-list")
    waiting = client.get(url, {"service": "VISA", "when": "waiting"})
    assert list(waiting.context["page_obj"]) == [case]
    assert waiting.context["summary"]["waiting"] == 1
    travelling = client.get(url, {"service": "VISA", "when": "travelling"})
    assert list(travelling.context["page_obj"]) == []
    assert client.get(url, {"when": "nonsense"}).context["when"] == ""


def test_cases_when_matches_case_summary(now, checklists, customer, seller, officer):
    case = _visa_case(customer, seller)
    case.appointment_at = timezone.now() + dt.timedelta(days=2)
    case.travel_date = timezone.localdate() + dt.timedelta(days=3)
    case.save()
    qs = ServiceCase.objects.visible_to(officer).open()
    summary = services.case_summary(officer, "VISA")
    for when in services.CASE_WHEN:
        assert services.cases_when(qs, when).count() == summary[when], when
    assert services.cases_when(qs, "").count() == qs.count()


def test_bookings_figures_filter_bar_and_directory(client, now, customer, seller, abc, officer):
    inv = make_invoice(customer, seller, [held_line(abc)])
    case = ServiceCase.objects.get(invoice_line__invoice=inv)
    client.force_login(officer)
    body = client.get(reverse("operations:bookings")).content.decode()
    assert "ven-kpis" in body and "ven-filterbar" in body and "ops-booking-dir" in body
    assert f"selected={case.pk}#booking" in body  # whole row opens the ticket panel
    assert "Clear all" not in body
    held = client.get(reverse("operations:bookings"), {"filter": "hold"}).content.decode()
    assert "Clear all" in held and 'aria-current="true"' in held


def _task(user, title, due):
    return services.create_task({"title": title, "due_at": due, "assigned_to": user}, user)


def test_tasks_cards_count_and_filter(client, now, officer):
    now_at = timezone.now()
    _task(officer, "Late one", now_at - dt.timedelta(hours=2))
    _task(officer, "Later today", now_at + dt.timedelta(hours=2))
    done = _task(officer, "Finished", now_at + dt.timedelta(days=3))
    services.complete_task(done, officer)
    client.force_login(officer)
    url = reverse("operations:tasks")
    resp = client.get(url)
    body = resp.content.decode()
    assert "ven-kpis" in body and "ven-filterbar" in body and "ops-task-dir" in body
    assert resp.context["summary"] == {"open": 2, "overdue": 1, "due_today": 1, "done_week": 1}
    overdue = client.get(url, {"due": "overdue"})
    assert [t.title for t, _bucket in overdue.context["rows"]] == ["Late one"]
    today = client.get(url, {"due": "today"})
    assert [t.title for t, _bucket in today.context["rows"]] == ["Later today"]
    assert "Clear all" in today.content.decode() and "Clear all" not in body
    searched = client.get(url, {"q": "late"})
    assert [t.title for t, _bucket in searched.context["rows"]] == ["Late one", "Later today"]


def test_tasks_scope_falls_back_to_mine(client, now, make_user):
    user = make_user(perms=["operations.view_task"])
    client.force_login(user)
    assert client.get(reverse("operations:tasks"), {"scope": "all"}).context["scope"] == "mine"
    assert client.get(reverse("operations:tasks"), {"scope": "x"}).context["scope"] == "mine"


def test_calendar_cards_filter_by_kind(client, now, officer):
    _task(officer, "Call VFS", timezone.now() + dt.timedelta(days=1))
    client.force_login(officer)
    url = reverse("operations:calendar")
    resp = client.get(url)
    body = resp.content.decode()
    assert "ven-kpis" in body and "ven-filterbar" in body and "Call VFS" in body
    assert resp.context["counts"]["task"] == 1
    other = client.get(url, {"kind": "appointment"}).content.decode()
    assert "Call VFS" not in other and "Nothing of this kind" in other
    assert "Call VFS" in client.get(url, {"kind": "task"}).content.decode()
    assert client.get(url, {"kind": "x"}).context["kind"] == ""


def test_case_detail_details_card_beside_activity(
    client, now, checklists, customer, seller, officer
):
    case = _visa_case(customer, seller)
    client.force_login(officer)
    body = client.get(reverse("operations:case-detail", args=[case.pk])).content.decode()
    assert "ven-profile" in body and "ven-history" in body and "ops-details" in body
    assert "Germany" in body and "{#" not in body
    assert f'href="/cases/{case.pk}/edit/"' in body
    assert "Edit details" not in body  # editing moved to its own page


def test_case_edit_form_saves_and_returns(client, now, checklists, customer, seller, officer):
    case = _visa_case(customer, seller)
    client.force_login(officer)
    url = reverse("operations:case-edit", args=[case.pk])
    resp = client.get(url)
    assert resp.status_code == 200 and "ven-sec" in resp.content.decode()
    assert [t.name for t in resp.templates][0] == "operations/case_form.html"
    resp = client.post(
        url,
        {
            "assigned_to": officer.pk,
            "travel_date": "2026-12-20",
            "submit_at": "VFS Gulshan",
            "appointment_at": "",
            "reference": "DE-778",
        },
    )
    assert resp.status_code == 302 and resp["Location"] == f"/cases/{case.pk}/"
    case.refresh_from_db()
    assert (case.reference, case.submit_at, case.assigned_to) == ("DE-778", "VFS Gulshan", officer)
    assert case.travel_date == dt.date(2026, 12, 20)


def test_case_edit_shows_errors_on_the_form(client, now, checklists, customer, seller, officer):
    case = _visa_case(customer, seller)
    client.force_login(officer)
    resp = client.post(
        reverse("operations:case-edit", args=[case.pk]),
        {"assigned_to": officer.pk, "travel_date": "not a date"},
    )
    assert resp.status_code == 200 and resp.context["form"].errors
    assert "Enter a valid date" in resp.content.decode()


def test_air_ticket_case_edit_returns_to_the_case_page(client, now, customer, seller, abc, officer):
    inv = make_invoice(customer, seller, [held_line(abc)])
    case = ServiceCase.objects.get(invoice_line__invoice=inv)
    client.force_login(officer)
    resp = client.post(reverse("operations:case-edit", args=[case.pk]), {"assigned_to": officer.pk})
    assert resp["Location"] == f"/cases/{case.pk}/?case=1"


def test_case_edit_hidden_without_permission_or_scope(
    client, now, checklists, customer, seller, make_user
):
    case = _visa_case(customer, seller)
    url = reverse("operations:case-edit", args=[case.pk])
    viewer = make_user(
        perms=["operations.view_servicecase"], levels={Module.OPERATIONS: DataLevel.COMPANY}
    )
    client.force_login(viewer)
    assert client.get(url).status_code == 404
    outsider = make_user(
        perms=["operations.view_servicecase", "operations.change_servicecase"],
        levels={Module.OPERATIONS: DataLevel.OWN},
        name="Other",
    )
    client.force_login(outsider)
    assert client.get(url).status_code == 404
