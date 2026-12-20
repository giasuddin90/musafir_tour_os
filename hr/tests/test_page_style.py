"""HR pages in the vendor and expense page style: figures, filter bar, directory, details + history,
and tables ten rows a page."""

from datetime import date, time
from decimal import Decimal as D

import pytest
from django.urls import reverse

from hr import services
from hr.models import AttendanceRecord

from .conftest import HR_VIEW_ONLY

pytestmark = pytest.mark.django_db


def _team(make_employee, n):
    return [make_employee(f"Employee {i:02d}") for i in range(n)]


def test_employee_list_figures_filter_bar_and_directory(client, now, hr_officer, make_employee):
    emp = make_employee("Nadia Rahman")
    client.force_login(hr_officer)
    body = client.get(reverse("hr:employee-list")).content.decode()
    assert "ven-kpis" in body and "ven-filterbar" in body and "hr-directory" in body
    assert f'data-href="/hr/employees/{emp.pk}/"' in body
    assert f'href="/hr/employees/{emp.pk}/edit/"' in body  # row menu
    assert "Clear all" not in body


def test_employee_list_pages_by_ten(client, now, hr_officer, make_employee):
    _team(make_employee, 11)
    client.force_login(hr_officer)
    url = reverse("hr:employee-list")
    first = client.get(url)
    assert len(first.context["page_obj"]) == 10 and "Showing 1–10 of 11" in first.content.decode()
    assert len(client.get(url, {"page": "2"}).context["page_obj"]) == 1


def test_employee_detail_details_history_and_paged_attendance(
    client, now, hr_officer, make_employee
):
    emp = make_employee("Imran Hossain")
    emp.designation = "Senior Sales Executive"
    emp.save()
    for day in range(1, 13):  # 12 days of November
        services.record_attendance(emp, date(2026, 11, day), check_in=time(9, 0))
    client.force_login(hr_officer)
    url = reverse("hr:employee-detail", args=[emp.pk])
    resp = client.get(url)
    body = resp.content.decode()
    assert "ven-profile" in body and "ven-history" in body and "hr-details" in body
    assert any(e["title"] == "Edited" for e in resp.context["history"])
    page = resp.context["attendance_page"]
    assert len(page) == 10 and "?att_page=2#attendance" in body
    assert resp.context["attendance_total"] == 12
    assert len(client.get(url, {"att_page": "2"}).context["attendance_page"]) == 2


def test_employee_history_hides_salary_changes_without_salary_rights(
    client, now, make_user, make_employee
):
    emp = make_employee()
    emp.basic_salary = D("99000")
    emp.save()
    viewer = make_user(perms=HR_VIEW_ONLY, name="Team lead")
    client.force_login(viewer)
    history = client.get(reverse("hr:employee-detail", args=[emp.pk])).context["history"]
    assert not any("salary" in e["text"].lower() for e in history)
    assert all(e["title"] != "Edited" for e in history)  # the only edit was the salary


def test_employee_form_in_vendor_form_style(client, now, hr_officer, make_employee):
    emp = make_employee()
    client.force_login(hr_officer)
    for url in (reverse("hr:employee-new"), reverse("hr:employee-edit", args=[emp.pk])):
        body = client.get(url).content.decode()
        assert "ven-form" in body and "ven-sec" in body and "ven-actions" in body


def test_attendance_sheet_pages_by_ten_and_saves_only_the_posted_page(
    client, now, hr_officer, make_employee
):
    team = _team(make_employee, 11)
    last = team[-1]  # alphabetically last: on page 2
    services.record_attendance(last, now, check_in=time(9, 15))
    client.force_login(hr_officer)
    url = reverse("hr:attendance")
    resp = client.get(url)
    assert len(resp.context["board_page"]) == 10 and "#sheet" in resp.content.decode()
    first = team[0]
    resp = client.post(
        url,
        {
            "date": now.isoformat(),
            "page": "1",
            f"in_{first.pk}": "09:05",
            f"out_{first.pk}": "",
            f"status_{first.pk}": "",
            f"note_{first.pk}": "",
        },
    )
    assert resp.status_code == 302
    assert AttendanceRecord.objects.get(employee=first, date=now).check_in == time(9, 5)
    # The employee on page 2 was not on the posted page and keeps their check-in.
    assert AttendanceRecord.objects.get(employee=last, date=now).check_in == time(9, 15)


def test_leave_list_directory_with_decisions_in_the_row_menu(
    client, now, hr_officer, make_employee, leave_types
):
    emp = make_employee("Tania Akter")
    services.request_leave(emp, leave_types["casual"], date(2026, 12, 2), date(2026, 12, 2))
    client.force_login(hr_officer)
    body = client.get(reverse("hr:leave-list")).content.decode()
    assert "ven-kpis" in body and "ven-filterbar" in body and "hr-leaves" in body
    assert 'value="approve"' in body and 'value="decline"' in body
    assert 'href="?status=PENDING"' in body  # the waiting card filters


def test_payroll_detail_pages_payslips_by_ten_with_whole_run_totals(
    client, now, hr_officer, make_employee
):
    _team(make_employee, 11)
    run = services.prepare_payroll(date(2026, 11, 1), hr_officer)
    client.force_login(hr_officer)
    url = reverse("hr:payroll-detail", args=[run.pk])
    resp = client.get(url)
    assert len(resp.context["slips_page"]) == 10 and "?page=2#payslips" in resp.content.decode()
    assert resp.context["totals"]["n"] == 11
    assert len(client.get(url, {"page": "2"}).context["slips_page"]) == 1


def test_payroll_list_figures_and_directory(client, now, hr_officer, make_employee, bank, salaries):
    make_employee()
    run = services.prepare_payroll(date(2026, 10, 1), hr_officer)
    services.approve_payroll(run, bank, hr_officer)
    services.mark_payroll_paid(run, hr_officer)
    client.force_login(hr_officer)
    resp = client.get(reverse("hr:payroll-list"))
    body = resp.content.decode()
    assert "ven-kpis" in body and "hr-runs" in body and f'data-href="/hr/payroll/{run.pk}/"' in body
    assert resp.context["last_paid"] == run
    assert resp.context["year_paid"] == run.totals()["net"]


def test_my_hr_pages_leave_requests(client, now, hr_officer, make_employee, leave_types):
    me = make_employee("Lima HR", user=hr_officer)
    workdays = [d for d in (date(2026, 12, n) for n in range(1, 20)) if services.leave_days(d, d)]
    for day in workdays[:11]:
        services.request_leave(me, leave_types["unpaid"], day, day)
    client.force_login(hr_officer)
    resp = client.get(reverse("hr:me"))
    assert len(resp.context["leaves_page"]) == 10
    assert "?leave_page=2#requests" in resp.content.decode()
