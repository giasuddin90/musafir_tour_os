"""HR pages: rendering, permissions (US9-4: salary invisible without HR rights) and form posts."""

from datetime import date, time
from decimal import Decimal as D

import pytest
from django.urls import reverse

from hr import services
from hr.models import AttendanceRecord, Employee, LeaveRequest

from .conftest import HR_VIEW_ONLY

pytestmark = pytest.mark.django_db


def test_overview_matches_prototype_sections(client, now, hr_officer, make_employee, leave_types):
    late = make_employee("Imran Hossain")
    services.record_attendance(late, now, check_in=time(9, 48))
    other = make_employee("Nadia Rahman")
    services.request_leave(
        other, leave_types["casual"], date(2026, 12, 2), date(2026, 12, 3), "Family event"
    )
    client.force_login(hr_officer)
    html = client.get(reverse("hr:overview")).content.decode()
    for text in (
        "HR & Payroll",
        "Attendance today",
        "Leave requests",
        "November payroll",
        "Imran Hossain",
        "Late",
        "Nadia Rahman",
        "Casual leave, 2 Dec–3 Dec",
        "Approve",
        "Run November payroll",
    ):
        assert text in html, text


def test_salary_hidden_without_hr_rights(client, now, make_user, make_employee):
    viewer = make_user(perms=HR_VIEW_ONLY, name="Team lead")
    emp = make_employee(basic_salary=D("54321"))
    client.force_login(viewer)
    assert client.get(reverse("hr:overview")).status_code == 200
    detail = client.get(reverse("hr:employee-detail", args=[emp.pk])).content.decode()
    listing = client.get(reverse("hr:employee-list")).content.decode()
    assert (
        "54,321" not in detail
        and "54,321" not in listing
        and "Payslips" not in detail
        and "Gross per month" not in detail
    )
    assert client.get(reverse("hr:payroll-list")).status_code == 404
    run = services.prepare_payroll(now, viewer)
    assert client.get(reverse("hr:payroll-detail", args=[run.pk])).status_code == 404
    slip = run.payslips.get()
    assert client.get(reverse("hr:payslip", args=[run.pk, slip.pk])).status_code == 404


def test_users_without_hr_permission_get_404(client, make_user):
    client.force_login(make_user(perms=["crm.view_lead"]))
    for name in (
        "hr:overview",
        "hr:employee-list",
        "hr:attendance",
        "hr:leave-list",
        "hr:payroll-list",
    ):
        assert client.get(reverse(name)).status_code == 404, name


def test_add_employee_and_salary_fields(client, now, hr_officer, branch):
    client.force_login(hr_officer)
    page = client.get(reverse("hr:employee-new")).content.decode()
    assert "Salary structure" in page
    response = client.post(
        reverse("hr:employee-new"),
        {
            "code": "MT-050",
            "full_name": "Rumana Sultana",
            "designation": "HR Officer",
            "branch": branch.pk,
            "joined_on": "2026-01-05",
            "status": "ACTIVE",
            "shift_start": "09:30",
            "shift_end": "18:00",
            "basic_salary": "25000",
            "allowances": "5000",
            "fixed_deduction": "0",
            "commission_percent": "0",
        },
    )
    emp = Employee.objects.get(code="MT-050")
    assert response.status_code == 302 and emp.gross_salary == D("30000")


def test_attendance_sheet_saves_rows(client, now, hr_officer, make_employee):
    a = make_employee("Rafiq Ahmed")
    b = make_employee("Shakil Ahmed")
    client.force_login(hr_officer)
    assert client.get(reverse("hr:attendance")).status_code == 200
    client.post(
        reverse("hr:attendance"),
        {
            "date": "2026-11-24",
            f"in_{a.pk}": "09:58",
            f"status_{b.pk}": "ABSENT",
            f"note_{b.pk}": "No call",
        },
    )
    assert AttendanceRecord.objects.get(employee=a).status == "LATE"
    assert AttendanceRecord.objects.get(employee=b).status == "ABSENT"


def test_leave_decide_from_overview(client, now, hr_officer, make_employee, leave_types):
    emp = make_employee()
    leave = services.request_leave(emp, leave_types["casual"], date(2026, 12, 2), date(2026, 12, 2))
    client.force_login(hr_officer)
    response = client.post(
        reverse("hr:leave-decide", args=[leave.pk]), {"decision": "approve", "next": "/hr/"}
    )
    assert response.status_code == 302 and response["Location"] == "/hr/"
    assert LeaveRequest.objects.get(pk=leave.pk).status == "APPROVED"


def test_payroll_flow_through_pages(client, now, hr_officer, make_employee, salaries, bank):
    make_employee()
    client.force_login(hr_officer)
    client.post(reverse("hr:payroll-prepare"), {"month": "2026-11"})
    run = services.PayrollRun.objects.get()
    assert client.get(reverse("hr:payroll-detail", args=[run.pk])).status_code == 200
    client.post(reverse("hr:payroll-approve", args=[run.pk]), {"paid_from": bank.pk})
    client.post(reverse("hr:payroll-paid", args=[run.pk]))
    run.refresh_from_db()
    assert run.status == "PAID"
    html = client.get(reverse("hr:overview")).content.decode()
    assert "Payslip sent to 1 employee" in html
    slip = run.payslips.get()
    assert "Net pay" in client.get(reverse("hr:payslip", args=[run.pk, slip.pk])).content.decode()


def test_my_hr_self_service(client, now, make_user, make_employee, leave_types):
    user = make_user(name="Nadia Rahman")
    emp = make_employee("Nadia Rahman", user=user)
    client.force_login(user)
    page = client.get(reverse("hr:me")).content.decode()
    assert "Check in" in page and "Request leave" in page
    client.post(reverse("hr:me-check"), {"action": "in"})
    assert AttendanceRecord.objects.get(employee=emp).check_in == time(10, 0)
    client.post(
        reverse("hr:me-leave"),
        {
            "leave_type": leave_types["casual"].pk,
            "start_date": "2026-12-02",
            "end_date": "2026-12-03",
        },
    )
    leave = LeaveRequest.objects.get(employee=emp)
    assert leave.days == 2
    client.post(reverse("hr:me-leave-cancel", args=[leave.pk]))
    assert LeaveRequest.objects.get(pk=leave.pk).status == "CANCELLED"


def test_menu_shows_people_group(client, now, hr_officer, make_user, make_employee):
    client.force_login(hr_officer)
    html = client.get(reverse("hr:overview")).content.decode()
    assert "HR &amp; payroll" in html and 'href="/hr/payroll/"' in html
    plain = make_user(perms=["crm.view_lead"])
    make_employee(user=plain)
    client.force_login(plain)
    home = client.get("/").content.decode()
    assert 'href="/hr/me/"' in home and 'href="/hr/payroll/"' not in home
