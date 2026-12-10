"""T049: audit viewer and menu."""

import pytest

from audit.models import AuditEntry
from core.constants import DataLevel, Module
from customers.tests.factories import CustomerFactory

pytestmark = pytest.mark.django_db


def test_audit_viewer_shows_phone_change(client, make_user):
    auditor = make_user(perms=["audit.view_auditentry"], levels={Module.AUDIT: DataLevel.COMPANY})
    customer = CustomerFactory(primary_phone="01711000001")
    client.force_login(auditor)
    customer.primary_phone = "01711000009"
    customer.save()
    response = client.get("/settings/audit/?action=UPDATE")
    assert response.status_code == 200
    assert b"+8801711000009" in response.content


def test_audit_needs_company_level(client, make_user):
    client.force_login(make_user(perms=["audit.view_auditentry"]))
    assert client.get("/settings/audit/").status_code == 404


def test_audit_filters(client, make_user):
    auditor = make_user(perms=["audit.view_auditentry"], levels={Module.AUDIT: DataLevel.COMPANY})
    client.force_login(auditor)
    response = client.get(
        f"/settings/audit/?user={auditor.pk}&action=CREATE&date_from=2020-01-01&date_to=2099-01-01"
    )
    assert response.status_code == 200
    assert AuditEntry.objects.exists()


def test_audit_record_type_filter_and_chips(client, make_user):
    auditor = make_user(perms=["audit.view_auditentry"], levels={Module.AUDIT: DataLevel.COMPANY})
    CustomerFactory()
    client.force_login(auditor)
    response = client.get("/settings/audit/")
    models = dict(response.context["models"])
    assert "customer" in models
    assert "auditentry" not in models
    filtered = client.get("/settings/audit/?model=customer&action=CREATE")
    entries = list(filtered.context["page_obj"])
    assert entries and all(e.content_type.model == "customer" for e in entries)
    chips = dict(filtered.context["active_filters"])
    assert "Create" in chips
    assert chips["Create"] == "?model=customer"
    html = filtered.content.decode()
    assert "Clear all" in html


def test_audit_filtered_empty(client, make_user):
    auditor = make_user(perms=["audit.view_auditentry"], levels={Module.AUDIT: DataLevel.COMPANY})
    client.force_login(auditor)
    html = client.get("/settings/audit/?object=zzz-no-such-record").content.decode()
    assert "No entries match these filters" in html
