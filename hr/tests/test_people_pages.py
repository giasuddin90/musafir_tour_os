"""HR people pages (part 1 of the UI polish): employee list strip, tabs, filters and row flags."""

from datetime import date
from decimal import Decimal as D

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from hr import services
from hr.constants import EmploymentStatus

from .conftest import HR_VIEW_ONLY

pytestmark = pytest.mark.django_db


def _on_leave(employee, leave_types, hr_officer, start, end, approve=True):
    leave = services.request_leave(employee, leave_types["casual"], start, end, "Family event")
    if approve:
        services.decide_leave(leave, True, hr_officer)
    return leave


# --------------------------------------------------------------------------- services


def test_employee_summary_counts_active_people(
    now, make_user, make_employee, other_branch, leave_types, hr_officer
):
    linked = make_employee("Rafiq Ahmed", user=make_user(name="Rafiq"))
    away = make_employee("Nadia Rahman", branch=other_branch, allowances=D("4000.50"))
    make_employee("Old Hand", status=EmploymentStatus.LEFT, left_on=date(2026, 1, 31))
    _on_leave(away, leave_types, hr_officer, now, date(2026, 11, 25))
    _on_leave(linked, leave_types, hr_officer, date(2026, 11, 26), date(2026, 11, 26))

    summary = services.employee_summary(now)

    assert summary == {
        "active": 2,
        "branches": 2,
        "on_leave": 1,
        "no_signin": 1,
        "gross": D("70000.50"),
    }


def test_employee_summary_with_no_employees(now):
    assert services.employee_summary(now) == {
        "active": 0,
        "branches": 0,
        "on_leave": 0,
        "no_signin": 0,
        "gross": D("0.00"),
    }


def test_approved_leaves_on_maps_only_approved_leave_covering_the_day(
    now, make_employee, leave_types, hr_officer
):
    away = make_employee("Nadia Rahman")
    asked = make_employee("Imran Hossain")
    later = make_employee("Rafiq Ahmed")
    leave = _on_leave(away, leave_types, hr_officer, now, date(2026, 11, 26))
    _on_leave(asked, leave_types, hr_officer, now, now, approve=False)
    _on_leave(later, leave_types, hr_officer, date(2026, 11, 30), date(2026, 11, 30))

    assert services.approved_leaves_on([away, asked, later], now) == {away.pk: leave}


# --------------------------------------------------------------------------- employee list


def test_employee_list_tabs_default_to_active_with_counts(client, now, hr_officer, make_employee):
    make_employee("Rafiq Ahmed")
    make_employee("Nadia Rahman")
    make_employee("Old Hand", status=EmploymentStatus.LEFT, left_on=date(2026, 1, 31))
    client.force_login(hr_officer)

    response = client.get(reverse("hr:employee-list"))
    names = [e.full_name for e in response.context["page_obj"]]
    assert names == ["Nadia Rahman", "Rafiq Ahmed"]
    assert response.context["status_counts"] == {"active": 2, "left": 1, "all": 3}
    html = response.content.decode()
    assert "Monthly gross" in html and "Showing 1–2 of 2" in html

    left = client.get(reverse("hr:employee-list"), {"status": "LEFT"})
    assert [e.full_name for e in left.context["page_obj"]] == ["Old Hand"]
    everyone = client.get(reverse("hr:employee-list"), {"status": ""})
    assert everyone.context["paginator"].count == 3


def test_employee_list_tab_counts_follow_search_and_branch(
    client, now, hr_officer, make_employee, other_branch
):
    make_employee("Rafiq Ahmed")
    make_employee("Rafiq Uddin", branch=other_branch)
    make_employee("Nadia Rahman")
    client.force_login(hr_officer)

    response = client.get(reverse("hr:employee-list"), {"q": "rafiq", "branch": other_branch.pk})
    assert [e.full_name for e in response.context["page_obj"]] == ["Rafiq Uddin"]
    assert response.context["status_counts"] == {"active": 1, "left": 0, "all": 1}


def test_employee_list_sign_in_filter_and_chips(
    client, now, hr_officer, make_user, make_employee, branch
):
    make_employee("Rafiq Ahmed", user=make_user(name="Rafiq"))
    make_employee("Nadia Rahman")
    client.force_login(hr_officer)
    url = reverse("hr:employee-list")

    none = client.get(url, {"signin": "none", "branch": branch.pk, "q": "nad"})
    assert [e.full_name for e in none.context["page_obj"]] == ["Nadia Rahman"]
    chips = dict(none.context["active_filters"])
    assert chips["No sign-in"] == f"?branch={branch.pk}&q=nad"
    assert chips["Dhaka"] == "?signin=none&q=nad"
    assert chips["“nad”"] == f"?signin=none&branch={branch.pk}"
    assert none.context["more_filters"] == 2

    linked = client.get(url, {"signin": "linked"})
    assert [e.full_name for e in linked.context["page_obj"]] == ["Rafiq Ahmed"]
    assert dict(linked.context["active_filters"]) == {"Sign-in linked": "?"}


def test_employee_list_flags_people_on_leave_and_without_sign_in(
    client, now, hr_officer, make_employee, leave_types
):
    away = make_employee("Nadia Rahman")
    _on_leave(away, leave_types, hr_officer, now, date(2026, 11, 26))
    client.force_login(hr_officer)

    html = client.get(reverse("hr:employee-list")).content.decode()
    assert "On leave" in html and "until 26 Nov" in html and "No sign-in" in html


def test_employee_list_empty_states(client, now, hr_officer, make_employee):
    client.force_login(hr_officer)
    url = reverse("hr:employee-list")
    assert "No employees yet" in client.get(url).content.decode()
    make_employee("Rafiq Ahmed")
    assert "No employees match" in client.get(url, {"q": "zzz"}).content.decode()


def test_employee_list_hides_gross_without_salary_rights(client, now, make_user, make_employee):
    make_employee(basic_salary=D("54321"))
    client.force_login(make_user(perms=HR_VIEW_ONLY, name="Team lead"))
    html = client.get(reverse("hr:employee-list")).content.decode()
    assert "Monthly gross" not in html and "60,321" not in html


def test_employee_list_query_count_does_not_grow(
    client, now, hr_officer, make_user, make_employee, leave_types
):
    client.force_login(hr_officer)
    url = reverse("hr:employee-list")

    def grow(n):
        for i in range(n):
            boss = make_employee(f"Boss {i}", user=make_user(name=f"Boss {i}"))
            emp = make_employee(f"Staff {i}", reports_to=boss)
            _on_leave(emp, leave_types, hr_officer, now, now)

    def count():
        with CaptureQueriesContext(connection) as ctx:
            assert client.get(url).status_code == 200
        return len(ctx.captured_queries)

    grow(1)
    few = count()
    grow(5)
    assert count() == few


# --------------------------------------------------------------------------- profile, overview, My HR


def test_employee_detail_shows_today_and_days_this_month(
    client, now, hr_officer, make_employee, leave_types
):
    from datetime import time

    emp = make_employee("Imran Hossain")
    services.record_attendance(emp, date(2026, 11, 23), check_in=time(9, 20))
    services.record_attendance(emp, now, check_in=time(9, 48))
    client.force_login(hr_officer)

    response = client.get(reverse("hr:employee-detail", args=[emp.pk]))
    assert response.context["month_counts"] == [("Present", "success", 1), ("Late", "warning", 1)]
    assert response.context["today_record"].check_in == time(9, 48)
    html = response.content.decode()
    assert "In at 09:48" in html and "Gross per month" in html and "Still to recover" in html


def test_employee_detail_shows_leave_today(client, now, hr_officer, make_employee, leave_types):
    emp = make_employee("Nadia Rahman")
    _on_leave(emp, leave_types, hr_officer, now, date(2026, 11, 26))
    client.force_login(hr_officer)

    html = client.get(reverse("hr:employee-detail", args=[emp.pk])).content.decode()
    assert "Until 26 Nov" in html and "No attendance recorded this month" in html


def test_overview_leave_rows_offer_decisions_only_to_approvers(
    client, now, hr_officer, make_user, make_employee, leave_types
):
    emp = make_employee("Nadia Rahman")
    services.request_leave(emp, leave_types["casual"], date(2026, 12, 2), date(2026, 12, 3), "Trip")
    client.force_login(hr_officer)
    html = client.get(reverse("hr:overview")).content.decode()
    assert 'value="approve"' in html and 'value="decline"' in html

    client.force_login(make_user(perms=HR_VIEW_ONLY, name="Team lead"))
    html = client.get(reverse("hr:overview")).content.decode()
    assert 'value="approve"' not in html and "Pending" in html


def test_my_hr_shows_check_in_and_cancel_for_future_leave(
    client, now, make_user, make_employee, leave_types
):
    user = make_user(name="Nadia")
    emp = make_employee("Nadia Rahman", user=user)
    services.request_leave(emp, leave_types["casual"], date(2026, 12, 2), date(2026, 12, 2), "")
    client.force_login(user)

    html = client.get(reverse("hr:me")).content.decode()
    assert 'value="in"' in html and "Cancel request" in html and "Request leave" in html


def test_my_hr_without_profile_explains_next_step(client, now, make_user):
    client.force_login(make_user(name="New starter"))
    assert "Ask HR to link it" in client.get(reverse("hr:me")).content.decode()
