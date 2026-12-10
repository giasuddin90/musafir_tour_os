"""HR settings pages: leave types and the HR policy form."""

import pytest

from hr.models import LeaveType

pytestmark = pytest.mark.django_db


def test_leave_type_list_rows(client, superadmin):
    LeaveType.objects.create(name="Annual leave", days_per_year=14)
    LeaveType.objects.create(name="Unpaid leave", days_per_year=0, is_paid=False)
    client.force_login(superadmin)
    response = client.get("/settings/leave-types/")
    assert "hr/settings/_leave_type_rows.html" in [t.name for t in response.templates]
    html = response.content.decode()
    assert "Paid" in html
    assert "Unpaid" in html
    assert "No yearly limit" in html
    assert ">14</td>" in html
    assert "Add leave type" in html


def test_leave_type_form_layout(client, superadmin):
    client.force_login(superadmin)
    response = client.get("/settings/leave-types/new/")
    names = [t.name for t in response.templates]
    assert "hr/settings/_leave_type_fields.html" in names
    assert "hr/settings/_leave_type_help.html" in names
    assert response.context["form"].fields["is_paid"].label == "Paid leave"
    assert "Add leave type" in response.content.decode()


def test_hr_policy_form_sections_and_translated_labels(client, superadmin):
    client.force_login(superadmin)
    response = client.get("/settings/hr-policy/")
    names = [t.name for t in response.templates]
    assert "hr/settings/_policy_fields.html" in names
    assert "hr/settings/_policy_help.html" in names
    form = response.context["form"]
    assert dict(form.fields["weekend"].choices)["FRI"] == "Friday"
    assert form.fields["days_per_month"].help_text.startswith("One day’s salary")
    html = response.content.decode()
    for heading in ("Lateness", "Salary", "Working week"):
        assert f">{heading}</h2>" in html
    assert "Save policy" in html


def test_hr_policy_still_saves(client, superadmin):
    from hr.models import HRPolicy

    client.force_login(superadmin)
    response = client.post(
        "/settings/hr-policy/",
        {
            "late_grace_minutes": 15,
            "lates_per_deduction": 3,
            "days_per_month": 30,
            "weekend": ["FRI", "SAT"],
        },
    )
    assert response.status_code == 302
    policy = HRPolicy.load()
    assert policy.weekend == "FRI,SAT"
    assert policy.late_grace_minutes == 15
