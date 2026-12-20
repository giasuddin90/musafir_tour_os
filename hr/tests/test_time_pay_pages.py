"""Time & pay pages (UI polish part 2): payroll list and run, attendance, leave, payslip."""

from datetime import date

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from core.money import format_bdt
from hr import services
from hr.models import PayrollRun

pytestmark = pytest.mark.django_db


def _html(client, url):
    response = client.get(url)
    assert response.status_code == 200
    return response.content.decode()


def _payroll_list_queries(client):
    with CaptureQueriesContext(connection) as ctx:
        _html(client, reverse("hr:payroll-list"))
    return len(ctx.captured_queries)


# --------------------------------------------------------------------------- payroll list


def test_payroll_list_sums_each_run_in_the_same_query(client, now, hr_officer, make_employee):
    make_employee("Imran Hossain")
    make_employee("Tania Akter")
    services.prepare_payroll(date(2026, 11, 1), hr_officer)
    client.force_login(hr_officer)
    one_run = _payroll_list_queries(client)
    services.prepare_payroll(date(2026, 10, 1), hr_officer)
    services.prepare_payroll(date(2026, 9, 1), hr_officer)
    assert _payroll_list_queries(client) == one_run

    assert [r.month.month for r in services.payroll_runs_with_totals()] == [11, 10, 9]
    rows = {run.pk: run for run in services.payroll_runs_with_totals()}
    for run in PayrollRun.objects.all():
        totals = run.totals()
        row = rows[run.pk]
        assert (row.slip_count, row.gross_total, row.net_total) == (
            totals["n"],
            totals["gross"],
            totals["net"],
        )
        assert row.deductions_total == totals["deductions"]


def test_payroll_list_pins_the_oldest_unpaid_run(
    client, now, hr_officer, make_employee, salaries, bank
):
    make_employee()
    october = services.prepare_payroll(date(2026, 10, 1), hr_officer)
    services.prepare_payroll(date(2026, 11, 1), hr_officer)
    client.force_login(hr_officer)
    html = _html(client, reverse("hr:payroll-list"))
    # The next step card names the oldest unpaid run and links to it.
    assert "Draft waiting for approval" in html
    assert f'data-kpi="next" href="{reverse("hr:payroll-detail", args=[october.pk])}"' in html

    services.approve_payroll(october, bank, hr_officer)
    html = _html(client, reverse("hr:payroll-list"))
    assert "Approved, waiting to be marked paid" in html and "October 2026" in html

    services.mark_payroll_paid(october, hr_officer)
    html = _html(client, reverse("hr:payroll-list"))
    assert "Draft waiting for approval" in html and "November 2026" in html
    assert "Last paid payroll" in html


def test_payroll_list_empty_says_what_to_do(client, now, hr_officer):
    client.force_login(hr_officer)
    html = _html(client, reverse("hr:payroll-list"))
    assert "calculate the first draft" in html
    assert "Next step" not in html


# --------------------------------------------------------------------------- payroll run


def test_payroll_run_next_step_follows_the_status(
    client, now, hr_officer, make_user, make_employee, salaries, bank
):
    make_employee()
    run = services.prepare_payroll(date(2026, 11, 1), hr_officer)
    url = reverse("hr:payroll-detail", args=[run.pk])
    client.force_login(hr_officer)

    html = _html(client, url)
    assert "Approve and book expenses" in html and 'name="paid_from"' in html
    assert "Recalculate" in html

    viewer = make_user(["hr.view_salary", "hr.view_payrollrun"], name="Payroll viewer")
    client.force_login(viewer)
    html = _html(client, url)
    assert "Waiting for approval." in html
    assert "Approve and book expenses" not in html and "Recalculate" not in html

    services.approve_payroll(run, bank, hr_officer)
    client.force_login(hr_officer)
    html = _html(client, url)
    assert "Mark paid and send" in html and "Recalculate" not in html

    services.mark_payroll_paid(run, hr_officer)
    html = _html(client, url)
    assert "Payslip sent to 1 employee." in html
    assert "Mark paid and send" not in html


def test_payroll_run_shows_totals_under_the_payslips(client, now, hr_officer, make_employee):
    make_employee("Imran Hossain")
    make_employee("Tania Akter")
    run = services.prepare_payroll(date(2026, 11, 1), hr_officer)
    client.force_login(hr_officer)
    html = _html(client, reverse("hr:payroll-detail", args=[run.pk]))
    assert 'class="hr-slips__foot"' in html
    assert format_bdt(run.totals()["net"]) in html
    assert '<span class="ven-count">2</span>' in html
    assert "ven-profile" in html and "ven-history" in html


# --------------------------------------------------------------------------- attendance


def test_attendance_summary_counts_against_all_employees(client, now, hr_officer, make_employee):
    make_employee("Imran Hossain")
    make_employee("Tania Akter")
    client.force_login(hr_officer)
    html = _html(client, reverse("hr:attendance"))
    assert "of 2 employees" in html
    assert "Save attendance" in html


def test_attendance_future_day_is_read_only_with_a_reason(client, now, hr_officer, make_employee):
    make_employee()
    client.force_login(hr_officer)
    html = _html(client, reverse("hr:attendance") + "?date=2026-11-30")
    assert "This day hasn" in html
    assert "Save attendance" not in html


def test_attendance_import_page_uses_form_sections(client, hr_officer):
    client.force_login(hr_officer)
    html = _html(client, reverse("hr:attendance-import"))
    assert "ven-sec" in html and "ven-actions" in html and "Import attendance" in html


# --------------------------------------------------------------------------- leave


def test_leave_tabs_count_each_status_for_the_search(
    client, now, hr_officer, make_employee, leave_types
):
    imran = make_employee("Imran Hossain")
    tania = make_employee("Tania Akter")
    services.request_leave(imran, leave_types["casual"], date(2026, 12, 2), date(2026, 12, 2))
    declined = services.request_leave(
        imran, leave_types["casual"], date(2026, 12, 9), date(2026, 12, 9)
    )
    services.decide_leave(declined, False, hr_officer, "Peak season")
    services.request_leave(tania, leave_types["annual"], date(2026, 12, 3), date(2026, 12, 3))
    client.force_login(hr_officer)

    html = _html(client, reverse("hr:leave-list"))
    assert ">Any status (3)</option>" in html
    assert ">Pending (2)</option>" in html
    assert ">Declined (1)</option>" in html
    assert "Note: Peak season" in html and "Clear all" not in html

    # The search narrows the counts; the status only narrows the rows.
    html = _html(client, reverse("hr:leave-list") + "?q=Imran&status=DECLINED")
    assert ">Any status (2)</option>" in html
    assert ">Pending (1)</option>" in html
    assert "Clear all" in html
    assert "Showing 1–1 of 1" in html
    assert "Tania Akter" not in html


def test_leave_list_hides_decisions_on_your_own_request(
    client, now, hr_officer, make_employee, leave_types
):
    mine = make_employee("Lima HR", user=hr_officer)
    services.request_leave(mine, leave_types["casual"], date(2026, 12, 2), date(2026, 12, 2))
    client.force_login(hr_officer)
    html = _html(client, reverse("hr:leave-list"))
    assert 'value="approve"' not in html

    other = make_employee("Tania Akter")
    services.request_leave(other, leave_types["casual"], date(2026, 12, 3), date(2026, 12, 3))
    html = _html(client, reverse("hr:leave-list"))
    assert html.count('value="approve"') == 1


def test_leave_list_empty_states(client, now, hr_officer):
    client.force_login(hr_officer)
    assert "No leave requests yet." in _html(client, reverse("hr:leave-list"))
    html = _html(client, reverse("hr:leave-list") + "?q=nobody")
    assert "No leave requests match." in html


def test_leave_form_groups_fields(client, now, hr_officer, make_employee, leave_types):
    make_employee()
    client.force_login(hr_officer)
    html = _html(client, reverse("hr:leave-new"))
    assert html.count("ven-sec__title") == 2 and "ven-actions" in html
    assert 'name="employee"' in html and 'name="reason"' in html


# --------------------------------------------------------------------------- payslip


def test_payslip_for_hr_goes_back_to_the_run_and_says_not_final(
    client, now, hr_officer, make_employee
):
    make_employee()
    run = services.prepare_payroll(date(2026, 11, 1), hr_officer)
    slip = run.payslips.get()
    client.force_login(hr_officer)
    html = _html(client, reverse("hr:payslip", args=[run.pk, slip.pk]))
    assert reverse("hr:payroll-detail", args=[run.pk]) in html
    assert "Not final." in html and "Net pay" in html


def test_own_payslip_goes_back_to_my_hr(
    client, now, hr_officer, make_user, make_employee, salaries, bank
):
    user = make_user(name="Imran Hossain")
    make_employee("Imran Hossain", user=user)
    run = services.prepare_payroll(date(2026, 11, 1), hr_officer)
    services.approve_payroll(run, bank, hr_officer)
    services.mark_payroll_paid(run, hr_officer)
    client.force_login(user)
    html = _html(client, reverse("hr:me-payslip", args=[run.payslips.get().pk]))
    assert reverse("hr:me") in html
    assert "Back to My HR" in html and "Not final." not in html
    assert "Paid on 24 Nov 2026 from DBBL current." in html


# --------------------------------------------------------------------------- access


@pytest.mark.parametrize(
    "name",
    ["hr:attendance", "hr:attendance-import", "hr:leave-list", "hr:leave-new", "hr:payroll-list"],
)
def test_time_and_pay_pages_are_404_without_access(client, make_user, name):
    client.force_login(make_user(name="No HR"))
    assert client.get(reverse(name)).status_code == 404
