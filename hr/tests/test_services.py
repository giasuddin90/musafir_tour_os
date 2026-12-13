"""Story 9 acceptance scenarios and payroll rules (FR-065…FR-067)."""

from datetime import date, time
from decimal import Decimal as D

import pytest

from core.exceptions import DomainError
from hr import services
from hr.constants import AttendanceStatus, LeaveStatus, PayrollStatus
from hr.models import HRPolicy

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------- US9-1: late arrivals


def test_check_in_after_shift_start_is_late(now, make_employee):
    emp = make_employee()
    record = services.record_attendance(emp, now, check_in=time(9, 48), check_out=time(17, 0))
    assert record.status == AttendanceStatus.LATE and record.is_late and record.left_early
    on_time = services.record_attendance(emp, now, check_in=time(9, 30), check_out=time(18, 5))
    assert (
        on_time.status == AttendanceStatus.PRESENT
        and not on_time.is_late
        and not on_time.left_early
    )


def test_grace_minutes_and_bad_times(now, make_employee):
    policy = HRPolicy.load()
    policy.late_grace_minutes = 15
    policy.save()
    emp = make_employee()
    assert (
        services.record_attendance(emp, now, check_in=time(9, 44)).status
        == AttendanceStatus.PRESENT
    )
    with pytest.raises(DomainError) as err:
        services.record_attendance(emp, now, check_in=time(10, 0), check_out=time(9, 0))
    assert err.value.code == "CHECK_OUT_BEFORE_IN"
    with pytest.raises(DomainError) as err:
        services.record_attendance(emp, date(2026, 11, 25), check_in=time(9, 0))
    assert err.value.code == "DATE_IN_FUTURE"


def test_mobile_check_in_and_out(now, make_employee, seller, time_machine):
    emp = make_employee(user=seller)
    record = services.self_check(seller, "in")
    assert record.check_in == time(10, 0) and record.is_late and record.source == "MOBILE"
    with pytest.raises(DomainError):
        services.self_check(seller, "in")
    time_machine.move_to("2026-11-24 18:30 +06:00", tick=False)
    record = services.self_check(seller, "out")
    assert record.check_out == time(18, 30) and not record.left_early
    assert emp.attendance.count() == 1


def test_biometric_import(now, make_employee, hr_officer):
    emp = make_employee()
    csv = (
        "employee_id,date,time\n"
        f"{emp.code},2026-11-23,09:20\n"
        f"{emp.code},2026-11-23,18:10\n"
        f"{emp.code},2026-11-24,09:51\n"
        "MT-999,2026-11-24,09:00\n"
    ).encode()
    result = services.import_biometric_csv(csv, hr_officer)
    assert result.saved == 2 and len(result.errors) == 1
    mon = emp.attendance.get(date=date(2026, 11, 23))
    assert (mon.check_in, mon.check_out, mon.status) == (time(9, 20), time(18, 10), "PRESENT")
    assert emp.attendance.get(date=now).status == "LATE"


def test_board_derives_missing_days(now, make_employee, leave_types):
    present = make_employee("Rafiq Ahmed")
    away = make_employee("Jahid Hasan")
    nobody = make_employee("Shakil Ahmed")
    services.record_attendance(present, now, check_in=time(9, 5))
    leave = services.request_leave(away, leave_types["casual"], now, now)
    services.decide_leave(leave, True, _approver())
    board = {row.employee.full_name: row for row in services.attendance_board(now)}
    assert board["Rafiq Ahmed"].status == "PRESENT"
    assert board["Jahid Hasan"].status == "ON_LEAVE"
    assert board["Shakil Ahmed"].label == "Not in yet"
    assert nobody.attendance.count() == 0


def _approver():
    from users.tests.factories import UserFactory

    return UserFactory(is_superuser=True)


# ---------------------------------------------------------------- US9-2: leave balance


def test_approving_two_days_leaves_three(now, make_employee, leave_types):
    emp = make_employee()
    annual = leave_types["annual"]  # 5 days a year
    leave = services.request_leave(emp, annual, date(2026, 12, 1), date(2026, 12, 2), "Family")
    assert leave.days == 2 and leave.status == LeaveStatus.PENDING
    services.decide_leave(leave, True, _approver())
    balance = next(b for b in services.leave_balances(emp, 2026) if b["type"] == annual)
    assert balance["taken"] == 2 and balance["remaining"] == 3


def test_leave_rules(now, make_employee, leave_types):
    emp = make_employee()
    annual = leave_types["annual"]
    # Thu 3 – Sat 5 Dec: Friday is the weekly day off, so 2 days.
    assert services.request_leave(emp, annual, date(2026, 12, 3), date(2026, 12, 5)).days == 2
    with pytest.raises(DomainError) as err:
        services.request_leave(emp, annual, date(2026, 12, 4), date(2026, 12, 4))
    assert err.value.code in ("LEAVE_OVERLAP", "LEAVE_NO_WORKING_DAYS")
    with pytest.raises(DomainError) as err:
        services.request_leave(emp, annual, date(2026, 12, 10), date(2026, 12, 17))
    assert err.value.code == "LEAVE_BALANCE_LOW"
    unpaid = services.request_leave(
        emp, leave_types["unpaid"], date(2026, 12, 10), date(2026, 12, 17)
    )
    assert unpaid.days == 7


def test_only_hr_or_manager_decide_and_never_self(now, make_employee, make_user, leave_types):
    manager_user = make_user(name="Sumaiya Khan")
    other_user = make_user(name="Someone Else")
    manager = make_employee("Sumaiya Khan", user=manager_user)
    emp = make_employee(reports_to=manager)
    leave = services.request_leave(emp, leave_types["casual"], date(2026, 12, 1), date(2026, 12, 1))
    assert services.can_decide(manager_user, leave)
    assert not services.can_decide(other_user, leave)
    with pytest.raises(DomainError):
        services.decide_leave(leave, True, other_user)
    services.decide_leave(leave, False, manager_user, "Busy week")
    leave.refresh_from_db()
    assert leave.status == LeaveStatus.DECLINED and leave.decision_note == "Busy week"
    own = services.request_leave(
        manager, leave_types["casual"], date(2026, 12, 2), date(2026, 12, 2)
    )
    assert not services.can_decide(manager_user, own)


# ---------------------------------------------------------------- US9-3: commission


def _paid_invoice(customer, seller, cash, price, paid=True):
    from sales.services import record_payment
    from sales.tests.factories import make_invoice, visa_line

    inv = make_invoice(customer, seller, [visa_line(price=price)])
    if paid:
        record_payment(
            customer,
            {"amount": price, "method": "CASH", "receiving_account": cash},
            [{"invoice": inv, "amount": price}],
            seller,
        )
    return inv


def test_one_percent_of_500000_is_5000(now, make_employee, seller, customer, cash):
    emp = make_employee(user=seller, commission_percent=D("1"))
    _paid_invoice(customer, seller, cash, "500000")
    _paid_invoice(customer, seller, cash, "80000", paid=False)  # unpaid: no commission
    run = services.prepare_payroll(now, seller)
    slip = run.payslips.get(employee=emp)
    assert slip.sales_total == D("500000.00") and slip.commission == D("5000.00")
    assert slip.gross == D("41000.00")  # 30,000 + 6,000 + 5,000


def test_sales_target_progress(now, make_employee, seller, customer, cash):
    emp = make_employee(user=seller)
    services.set_sales_target(emp, now, "1000000")
    _paid_invoice(customer, seller, cash, "250000")
    progress = services.target_progress(emp, now)
    assert progress["achieved"] == D("250000.00") and progress["percent"] == 25


# ---------------------------------------------------------------- payroll: deductions, approval, payment


def test_payslip_includes_late_leave_advance_and_commission(
    now, make_employee, seller, customer, cash, leave_types, hr_officer, time_machine
):
    emp = make_employee(user=seller, commission_percent=D("1"))  # basic 30,000 → 1,000 a day
    _paid_invoice(customer, seller, cash, "100000")
    for day in (2, 3, 4):  # three late days = one day's deduction
        services.record_attendance(emp, date(2026, 11, day), check_in=time(9, 45))
    services.record_attendance(emp, date(2026, 11, 5), status=AttendanceStatus.ABSENT)
    leave = services.request_leave(emp, leave_types["casual"], date(2026, 11, 9), date(2026, 11, 9))
    services.decide_leave(leave, True, hr_officer)
    services.record_advance(
        emp,
        {"given_on": date(2026, 11, 1), "amount": "10000", "monthly_recovery": "2500"},
        hr_officer,
    )
    slip = services.prepare_payroll(now, hr_officer).payslips.get(employee=emp)
    assert slip.late_days == 3 and slip.late_deduction == D("1000.00")
    assert slip.unpaid_leave_days == 1 and slip.unpaid_leave_deduction == D("1000.00")
    assert slip.paid_leave_days == 1
    assert slip.commission == D("1000.00") and slip.advance_recovery == D("2500.00")
    assert slip.net == D("37000.00") - D("1000") - D("1000") - D("2500")


def test_approve_books_salary_expense_then_pay_sends_payslips(
    now, make_employee, seller, hr_officer, salaries, bank
):
    from core.models import Notification

    emp = make_employee(user=seller)
    make_employee("Tahmina Akter", basic_salary=D("20000"), allowances=D("0"))
    run = services.prepare_payroll(now, hr_officer)
    assert run.totals()["net"] == D("56000.00")
    services.approve_payroll(run, bank, hr_officer)
    run.refresh_from_db()
    assert run.status == PayrollStatus.APPROVED
    expense = run.expenses.get()
    assert expense.category == salaries and expense.amount == D("56000.00")
    assert expense.payee == "November 2026 payroll"
    with pytest.raises(DomainError):
        services.prepare_payroll(now, hr_officer)  # locked once approved
    assert services.mark_payroll_paid(run, hr_officer) == 1  # only the employee with a sign-in
    assert Notification.objects.filter(user=seller, kind="PAYSLIP_READY").exists()
    assert run.payslips.filter(sent_at__isnull=True).count() == 0
    # the advance outstanding after an approved run counts recoveries
    assert services.advance_outstanding(emp) == 0


def test_approve_with_no_salary_cost_books_no_expense(
    now, make_employee, hr_officer, salaries, bank
):
    make_employee("Unpaid Intern", basic_salary=D("0"), allowances=D("0"))
    run = services.prepare_payroll(now, hr_officer)
    services.approve_payroll(run, bank, hr_officer)
    run.refresh_from_db()
    assert run.status == PayrollStatus.APPROVED and not run.expenses.exists()


def test_advance_recovered_across_months(
    now, make_employee, hr_officer, salaries, bank, time_machine
):
    emp = make_employee()
    services.record_advance(
        emp,
        {"given_on": date(2026, 10, 1), "amount": "4000", "monthly_recovery": "2500"},
        hr_officer,
    )
    time_machine.move_to("2026-10-28 10:00 +06:00", tick=False)
    october = services.prepare_payroll(date(2026, 10, 1), hr_officer)
    assert october.payslips.get().advance_recovery == D("2500.00")
    services.approve_payroll(october, bank, hr_officer)
    time_machine.move_to("2026-11-24 10:00 +06:00", tick=False)
    november = services.prepare_payroll(now, hr_officer)
    assert november.payslips.get().advance_recovery == D("1500.00")
    assert services.advance_outstanding(emp) == D("1500.00")


def test_future_month_refused(now, hr_officer):
    with pytest.raises(DomainError) as err:
        services.prepare_payroll(date(2026, 12, 1), hr_officer)
    assert err.value.code == "MONTH_IN_FUTURE"
