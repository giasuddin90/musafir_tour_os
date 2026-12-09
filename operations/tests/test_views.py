"""Operations pages: rendering, actions, permissions and the OPERATIONS data level."""

import pytest
from django.urls import reverse

from core.constants import DataLevel, Module
from core.models import Country
from operations.models import ChecklistTemplate, ServiceCase
from sales.tests.factories import make_invoice

from .test_services import held_line, schengen_line

pytestmark = pytest.mark.django_db


def test_bookings_page_matches_prototype(client, now, customer, seller, abc, officer):
    inv = make_invoice(customer, seller, [held_line(abc)])
    case = ServiceCase.objects.get(invoice_line__invoice=inv)
    client.force_login(officer)
    html = client.get(reverse("operations:bookings")).content.decode()
    for text in (
        "Bookings & tickets",
        "OP-02",
        "On hold",
        "Issued this month",
        "ABC123",
        "Issue ticket",
        "Release hold",
    ):
        assert text in html, text
    response = client.post(
        reverse("operations:booking-action", args=[case.pk, "issue"]), {"ticket_no": "065-1"}
    )
    assert response.status_code == 302 and f"selected={case.pk}" in response["Location"]
    case.refresh_from_db()
    assert case.stage == "ISSUED"
    html = client.get(
        f"{reverse('operations:bookings')}?filter=issued&selected={case.pk}"
    ).content.decode()
    assert "065-1" in html


def test_visa_case_page_and_actions(client, now, checklists, customer, seller, officer):
    inv = make_invoice(customer, seller, [schengen_line()])
    case = ServiceCase.objects.get(invoice_line__invoice=inv)
    client.force_login(officer)
    url = reverse("operations:case-detail", args=[case.pk])
    html = client.get(url).content.decode()
    for text in (
        "Visa case",
        "VS-03",
        "Document checklist",
        "Bank statement",
        "Next step",
        "Move to checklist",
        "Activity",
    ):
        assert text in html, text
    client.post(reverse("operations:case-action", args=[case.pk, "advance"]))
    client.post(reverse("operations:case-action", args=[case.pk, "advance"]))
    response = client.post(
        reverse("operations:case-action", args=[case.pk, "advance"]), follow=True
    )
    assert "not received yet" in response.content.decode()
    case.refresh_from_db()
    assert case.stage == "DOCUMENTS"
    doc = case.documents.get(name="Bank statement")
    client.post(
        reverse("operations:document-action", args=[case.pk, doc.pk, "verify"]), {"verified": "1"}
    )
    doc.refresh_from_db()
    assert doc.status == "VERIFIED"
    assert client.get(reverse("operations:case-list")).status_code == 200


def test_sales_exec_sees_only_own_cases(client, now, checklists, customer, seller, make_user):
    make_invoice(customer, seller, [schengen_line()])
    other = make_user(
        perms=["operations.view_servicecase"],
        levels={Module.OPERATIONS: DataLevel.OWN},
        name="Exec",
    )
    client.force_login(other)
    assert "No cases match" in client.get(reverse("operations:case-list")).content.decode()
    case = ServiceCase.objects.get()
    assert client.get(reverse("operations:case-detail", args=[case.pk])).status_code == 404


def test_pages_hidden_without_permission(client, make_user):
    client.force_login(make_user(perms=["crm.view_lead"]))
    for name in (
        "operations:bookings",
        "operations:case-list",
        "operations:tasks",
        "operations:calendar",
    ):
        assert client.get(reverse(name)).status_code == 404, name


def test_tasks_calendar_and_checklist_settings(client, now, officer):
    client.force_login(officer)
    client.post(
        reverse("operations:tasks"),
        {"title": "Call VFS", "due_at": "2026-11-24T16:00", "assigned_to": officer.pk},
    )
    assert "Call VFS" in client.get(reverse("operations:tasks")).content.decode()
    assert "Call VFS" in client.get(reverse("operations:calendar")).content.decode()
    client.post(
        reverse("operations:checklist-new"),
        {
            "name": "Japan tourist",
            "service_type": "VISA",
            "countries": [Country.objects.get(code="JP").pk],
            "items": "Passport | Valid 6 months\n?Cover letter",
            "is_active": "on",
        },
    )
    template = ChecklistTemplate.objects.get(name="Japan tourist")
    assert [(i.name, i.is_mandatory) for i in template.items.all()] == [
        ("Passport", True),
        ("Cover letter", False),
    ]
