"""HR & payroll pages (prototype HR-01; FR-064…FR-068).

Missing permissions answer 404 (ModulePermissionRequiredMixin), so salary pages simply do not exist for
roles without `hr.view_salary` (US9-4).
"""

from __future__ import annotations

import datetime as dt
from collections import Counter
from typing import Any

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import ListView

from audit.services import history_entries
from core.constants import PAGE_SIZE
from core.dates import month_bounds
from core.exceptions import DomainError
from core.mixins import ModulePermissionRequiredMixin
from core.views_generic import SettingsCreateView, SettingsListView, SettingsUpdateView
from hr import services
from hr.constants import STATUS_TONE, AttendanceStatus, EmploymentStatus, LeaveStatus, PayrollStatus
from hr.forms import (
    ROW_STATUSES,
    SALARY_FIELDS,
    AdvanceForm,
    BiometricImportForm,
    EmployeeDocumentForm,
    EmployeeForm,
    HRPolicyForm,
    LeaveRequestForm,
    LeaveTypeForm,
    PayrollMonthForm,
    SalesTargetForm,
)
from hr.models import (
    AttendanceRecord,
    Employee,
    EmployeeDocument,
    HRPolicy,
    LeaveRequest,
    LeaveType,
    PayrollRun,
    Payslip,
)


def _parse_day(value: str | None, default: dt.date) -> dt.date:
    try:
        return dt.date.fromisoformat(value) if value else default
    except ValueError:
        return default


def _parse_time(value: str | None) -> dt.time | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return dt.time.fromisoformat(value[:5])
    except ValueError:
        raise DomainError("TIME_INVALID", f"“{value}” is not a time (HH:MM).") from None


def _money_accounts() -> Any:
    from finance.models import MoneyAccount

    return MoneyAccount.objects.filter(is_active=True)


# --------------------------------------------------------------------------- overview (HR-01)


class HROverviewView(ModulePermissionRequiredMixin, View):
    """Attendance today, leave requests and this month's payroll on one page."""

    permission_required = "hr.view_employee"

    def get(self, request: HttpRequest) -> HttpResponse:
        """Render the prototype HR & payroll screen."""
        ctx = services.overview()
        can_salary = request.user.has_perm("hr.view_salary")
        ctx.update(
            {
                "can_salary": can_salary,
                "board_page": Paginator(ctx["board"], PAGE_SIZE).get_page(request.GET.get("page")),
                "totals": ctx["run"].totals() if ctx["run"] and can_salary else None,
                "accounts": _money_accounts(),
                "month_form": PayrollMonthForm(),
                "can_decide": request.user.has_perm("hr.approve_leave"),
                "tones": STATUS_TONE,
            }
        )
        return render(request, "hr/overview.html", ctx)


# --------------------------------------------------------------------------- employees (FR-064)


# `?signin=` value → `user__isnull` (the list's "Sign-in" filter).
SIGNIN_FILTERS = {"linked": False, "none": True}


class EmployeeListView(ModulePermissionRequiredMixin, ListView):
    """Search and filter employees; status tabs with counts and a summary strip."""

    permission_required = "hr.view_employee"
    template_name = "hr/employee_list.html"
    paginate_by = PAGE_SIZE

    def _filtered(self) -> Any:
        """Search and sign-in filters, but not status: the tabs count across statuses."""
        g = self.request.GET
        qs = Employee.objects.select_related("reports_to", "user")
        if g.get("signin") in SIGNIN_FILTERS:
            qs = qs.filter(user__isnull=SIGNIN_FILTERS[g["signin"]])
        q = (g.get("q") or "").strip()
        if q:
            qs = qs.filter(
                Q(full_name__icontains=q)
                | Q(code__icontains=q)
                | Q(designation__icontains=q)
                | Q(mobile__icontains=q)
            )
        return qs

    def get_queryset(self) -> Any:
        """Filtered list, active employees by default (`?status=` with no value shows everyone)."""
        qs = self._filtered()
        status = self.request.GET.get("status", EmploymentStatus.ACTIVE)
        if status:
            qs = qs.filter(status=status)
        return qs.order_by("full_name")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Figure cards, the filter bar's values and counts, and each row's leave today."""
        ctx = super().get_context_data(**kwargs)
        today = timezone.localdate()
        page = ctx["page_obj"]
        rows = list(page.object_list)
        leaves = services.approved_leaves_on(rows, today)
        for row in rows:
            setattr(row, "leave_today", leaves.get(row.pk))
        page.object_list = rows
        g = self.request.GET
        status = g.get("status", EmploymentStatus.ACTIVE)
        query = (g.get("q") or "").strip()
        signin = g.get("signin") if g.get("signin") in SIGNIN_FILTERS else ""
        searched = bool(query or signin)
        ctx.update(
            {
                "status": status,
                "query": query,
                "signin": signin,
                "searched": searched,
                "filtered": searched or status != EmploymentStatus.ACTIVE,
                "status_counts": self._filtered().aggregate(
                    active=Count("pk", filter=Q(status=EmploymentStatus.ACTIVE)),
                    left=Count("pk", filter=Q(status=EmploymentStatus.LEFT)),
                    all=Count("pk"),
                ),
                "summary": services.employee_summary(today),
                "can_salary": self.request.user.has_perm("hr.view_salary"),
                "tones": STATUS_TONE,
            }
        )
        return ctx


class EmployeeCreateView(ModulePermissionRequiredMixin, View):
    """Add employee; `?user=<id>` prefills from the staff profile."""

    permission_required = "hr.add_employee"

    def _form(self, request: HttpRequest, data: Any = None) -> EmployeeForm:
        initial: dict[str, Any] = {"joined_on": timezone.localdate()}
        if request.GET.get("user"):
            from users.models import User

            user = (
                User.objects.filter(pk=request.GET["user"]).select_related("staff_profile").first()
            )
            if user is not None:
                profile = getattr(user, "staff_profile", None)
                initial.update(
                    {
                        "user": user.pk,
                        "full_name": user.full_name,
                        "email": user.email,
                        "mobile": user.mobile,
                        "designation": profile.designation if profile else "",
                    }
                )
        return EmployeeForm(
            data,
            request.FILES or None,
            initial=initial,
            show_salary=request.user.has_perm("hr.view_salary"),
        )

    def get(self, request: HttpRequest) -> HttpResponse:
        """Blank form."""
        return render(
            request, "hr/employee_form.html", {"form": self._form(request), "is_new": True}
        )

    def post(self, request: HttpRequest) -> HttpResponse:
        """Save."""
        form = self._form(request, request.POST)
        if form.is_valid():
            employee = form.save()
            messages.success(request, _("%(name)s added.") % {"name": employee})
            return redirect("hr:employee-detail", pk=employee.pk)
        return render(request, "hr/employee_form.html", {"form": form, "is_new": True})


class EmployeeEditView(ModulePermissionRequiredMixin, View):
    """Edit employee profile (salary only with `hr.view_salary`)."""

    permission_required = "hr.change_employee"

    def _form(self, request: HttpRequest, employee: Employee, data: Any = None) -> EmployeeForm:
        return EmployeeForm(
            data, instance=employee, show_salary=request.user.has_perm("hr.view_salary")
        )

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Form."""
        employee = get_object_or_404(Employee, pk=pk)
        return render(
            request,
            "hr/employee_form.html",
            {"form": self._form(request, employee), "employee": employee},
        )

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Save."""
        employee = get_object_or_404(Employee, pk=pk)
        form = self._form(request, employee, request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, _("Changes saved."))
            return redirect("hr:employee-detail", pk=employee.pk)
        return render(request, "hr/employee_form.html", {"form": form, "employee": employee})


class EmployeeDetailView(ModulePermissionRequiredMixin, View):
    """Profile, documents, leave balances, this month's attendance and (for HR) pay."""

    permission_required = "hr.view_employee"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Render the profile."""
        employee = get_object_or_404(Employee.objects.select_related("reports_to", "user"), pk=pk)
        today = timezone.localdate()
        start, end = month_bounds(today)
        can_salary = request.user.has_perm("hr.view_salary")
        attendance = list(
            AttendanceRecord.objects.filter(
                employee=employee, date__gte=start, date__lte=end
            ).order_by("-date")
        )
        balances = services.leave_balances(employee)
        g = request.GET
        ctx: dict[str, Any] = {
            "employee": employee,
            "today": today,
            "balances": balances,
            "leave_taken": sum(b["taken"] for b in balances),
            # Salary fields stay out of the history for staff who may not see salaries.
            "history": history_entries(employee, hidden=() if can_salary else SALARY_FIELDS),
            "attendance_total": len(attendance),
            "attendance_page": Paginator(attendance, PAGE_SIZE).get_page(g.get("att_page")),
            "month_counts": _attendance_counts(attendance),
            "today_record": next((a for a in attendance if a.date == today), None),
            "today_leave": services.approved_leave_on(employee, today),
            "leaves": employee.leave_requests.select_related("leave_type")[:5],
            "documents": employee.documents.all(),
            "reports": employee.direct_reports.filter(status=EmploymentStatus.ACTIVE),
            "doc_form": EmployeeDocumentForm(),
            "can_salary": can_salary,
            "tones": STATUS_TONE,
            "progress": services.target_progress(employee, today),
        }
        if can_salary:
            ctx.update(
                {
                    "advances": employee.advances.all()[:10],
                    "advance_outstanding": services.advance_outstanding(employee),
                    "payslips_page": Paginator(
                        employee.payslips.select_related("run").order_by("-run__month"), PAGE_SIZE
                    ).get_page(g.get("slips_page")),
                    "advance_form": AdvanceForm(initial={"given_on": today}),
                    "target_form": SalesTargetForm(initial={"month": today.replace(day=1)}),
                }
            )
        return render(request, "hr/employee_detail.html", ctx)


def _attendance_counts(records: list[AttendanceRecord]) -> list[tuple[str, str, int]]:
    """(label, chip tone, days) for each attendance status in `records`, in sheet order."""
    counts = Counter(record.status for record in records)
    return [
        (str(label), STATUS_TONE[value], counts[value])
        for value, label in AttendanceStatus.choices
        if counts[value]
    ]


class EmployeeDocumentUploadView(ModulePermissionRequiredMixin, View):
    """Attach a document."""

    permission_required = "hr.change_employee"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Upload."""
        employee = get_object_or_404(Employee, pk=pk)
        form = EmployeeDocumentForm(request.POST, request.FILES)
        if form.is_valid():
            EmployeeDocument.objects.create(
                employee=employee,
                title=form.cleaned_data["title"],
                file=form.cleaned_data["file"],
                uploaded_by=request.user,
            )
            messages.success(request, _("Document uploaded."))
        else:
            for errors in form.errors.values():
                for error in errors:
                    messages.error(request, str(error))
        return redirect("hr:employee-detail", pk=employee.pk)


class EmployeeDocumentDownloadView(ModulePermissionRequiredMixin, View):
    """Serve a document from private storage."""

    permission_required = "hr.view_employee"

    def get(self, request: HttpRequest, pk: Any, doc: int) -> FileResponse:
        """Stream the file."""
        document = get_object_or_404(EmployeeDocument, pk=doc, employee_id=pk)
        try:
            handle = document.file.open("rb")
        except FileNotFoundError as err:
            raise Http404 from err
        return FileResponse(handle, filename=document.file.name.rsplit("/", 1)[-1])


class AdvanceCreateView(ModulePermissionRequiredMixin, View):
    """Record a salary advance."""

    permission_required = ("hr.view_salary", "hr.add_salaryadvance")

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Save."""
        employee = get_object_or_404(Employee, pk=pk)
        form = AdvanceForm(request.POST)
        if form.is_valid():
            try:
                services.record_advance(employee, form.cleaned_data, request.user)
            except DomainError as err:
                messages.error(request, err.message)
            else:
                messages.success(request, _("Advance recorded."))
        else:
            messages.error(request, _("Check the advance amounts."))
        return redirect("hr:employee-detail", pk=employee.pk)


class SalesTargetView(ModulePermissionRequiredMixin, View):
    """Set a monthly sales target."""

    permission_required = ("hr.view_salary", "hr.add_salestarget")

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Save."""
        employee = get_object_or_404(Employee, pk=pk)
        form = SalesTargetForm(request.POST)
        if form.is_valid():
            try:
                services.set_sales_target(
                    employee, form.cleaned_data["month"], form.cleaned_data["amount"]
                )
            except DomainError as err:
                messages.error(request, err.message)
            else:
                messages.success(request, _("Sales target saved."))
        else:
            messages.error(request, _("Check the month and amount."))
        return redirect("hr:employee-detail", pk=employee.pk)


# --------------------------------------------------------------------------- attendance (FR-065)


class AttendanceView(ModulePermissionRequiredMixin, View):
    """One day's sheet for every employee; HR edits times inline and saves them together."""

    permission_required = "hr.view_attendancerecord"

    def _context(self, request: HttpRequest, day: dt.date, page: Any) -> dict[str, Any]:
        board = services.attendance_board(day)
        return {
            "day": day,
            "today": timezone.localdate(),
            "prev_day": day - dt.timedelta(days=1),
            "next_day": day + dt.timedelta(days=1),
            "board": board,
            "board_page": Paginator(board, PAGE_SIZE).get_page(page),
            "row_statuses": ROW_STATUSES,
            "can_edit": request.user.has_perm("hr.add_attendancerecord")
            and day <= timezone.localdate(),
            "is_future": day > timezone.localdate(),
            "counts": {
                "total": len(board),
                "present": sum(
                    r.status in (AttendanceStatus.PRESENT, AttendanceStatus.LATE) for r in board
                ),
                "late": sum(r.status == AttendanceStatus.LATE for r in board),
                "leave": sum(r.status == AttendanceStatus.ON_LEAVE for r in board),
                "absent": sum(r.status == AttendanceStatus.ABSENT for r in board),
            },
        }

    def get(self, request: HttpRequest) -> HttpResponse:
        """Sheet for `?date=` (default today)."""
        day = _parse_day(request.GET.get("date"), timezone.localdate())
        return render(
            request, "hr/attendance.html", self._context(request, day, request.GET.get("page"))
        )

    def post(self, request: HttpRequest) -> HttpResponse:
        """Save every row that has a time or a status."""
        if not request.user.has_perm("hr.add_attendancerecord"):
            raise Http404
        day = _parse_day(request.POST.get("date"), timezone.localdate())
        saved, errors = 0, []
        for employee in services.active_employees(day):
            key = str(employee.pk)
            # The sheet shows ten employees a page: rows not on the posted page are left alone.
            if not any(
                f"{field}_{key}" in request.POST for field in ("in", "out", "status", "note")
            ):
                continue
            check_in = request.POST.get(f"in_{key}")
            check_out = request.POST.get(f"out_{key}")
            status = request.POST.get(f"status_{key}", "")
            note = (request.POST.get(f"note_{key}") or "").strip()[:200]
            existing = AttendanceRecord.objects.filter(employee=employee, date=day).first()
            if not (check_in or check_out or status or existing):
                continue
            try:
                if (
                    existing
                    and existing.check_in == _parse_time(check_in)
                    and existing.check_out == _parse_time(check_out)
                    and existing.note == note
                    and (not status or existing.status == status)
                ):
                    continue
                services.record_attendance(
                    employee,
                    day,
                    check_in=_parse_time(check_in),
                    check_out=_parse_time(check_out),
                    status=status,
                    note=note,
                    source=existing.source if existing and not status else "MANUAL",
                    by_user=request.user,
                )
                saved += 1
            except DomainError as err:
                errors.append(f"{employee}: {err.message}")
        for error in errors:
            messages.error(request, error)
        if saved:
            messages.success(request, _("Attendance saved for %(n)s employee(s).") % {"n": saved})
        elif not errors:
            messages.info(request, _("Nothing changed."))
        page = request.POST.get("page", "")
        suffix = f"&page={page}" if page.isdigit() and page != "1" else ""
        return redirect(f"{request.path}?date={day.isoformat()}{suffix}")


class AttendanceImportView(ModulePermissionRequiredMixin, View):
    """Import a biometric device export."""

    permission_required = "hr.add_attendancerecord"

    def get(self, request: HttpRequest) -> HttpResponse:
        """Upload form."""
        return render(request, "hr/attendance_import.html", {"form": BiometricImportForm()})

    def post(self, request: HttpRequest) -> HttpResponse:
        """Import and report."""
        form = BiometricImportForm(request.POST, request.FILES)
        result = None
        if form.is_valid():
            try:
                result = services.import_biometric_csv(
                    form.cleaned_data["file"].read(), request.user
                )
            except DomainError as err:
                form.add_error("file", err.message)
            else:
                messages.success(
                    request, _("%(n)s attendance day(s) imported.") % {"n": result.saved}
                )
        return render(request, "hr/attendance_import.html", {"form": form, "result": result})


# --------------------------------------------------------------------------- leave (FR-066)


class LeaveListView(ModulePermissionRequiredMixin, ListView):
    """All leave requests, pending first."""

    permission_required = "hr.view_leaverequest"
    template_name = "hr/leave_list.html"
    paginate_by = PAGE_SIZE

    def _searched(self) -> Any:
        """Search by name or employee ID, but not status: the tabs count across statuses."""
        qs = LeaveRequest.objects.select_related("employee", "leave_type", "decided_by")
        q = (self.request.GET.get("q") or "").strip()
        if q:
            qs = qs.filter(Q(employee__full_name__icontains=q) | Q(employee__code__icontains=q))
        return qs

    def get_queryset(self) -> Any:
        """Filtered by search and status."""
        qs = self._searched()
        if self.request.GET.get("status"):
            qs = qs.filter(status=self.request.GET["status"])
        return qs.order_by("-created_at")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Status tabs with counts (one grouped query) and the decide permission."""
        ctx = super().get_context_data(**kwargs)
        counts = dict(self._searched().order_by().values_list("status").annotate(n=Count("pk")))
        tabs = [("", _("All"), sum(counts.values()))]
        tabs += [(value, label, counts.get(value, 0)) for value, label in LeaveStatus.choices]
        status = self.request.GET.get("status") or ""
        query = (self.request.GET.get("q") or "").strip()
        today = timezone.localdate()
        ctx.update(
            {
                "status": status,
                "status_label": dict(LeaveStatus.choices).get(status, ""),
                "query": query,
                "filtered": bool(status or query),
                "status_tabs": tabs,
                "tones": STATUS_TONE,
                "can_decide": self.request.user.has_perm("hr.approve_leave"),
                "pending_count": LeaveRequest.objects.filter(status=LeaveStatus.PENDING).count(),
                "upcoming_count": LeaveRequest.objects.filter(
                    status=LeaveStatus.APPROVED, start_date__gte=today
                ).count(),
                "on_leave_today": services.employee_summary(today)["on_leave"],
            }
        )
        return ctx


class LeaveCreateView(ModulePermissionRequiredMixin, View):
    """HR records a request for any employee."""

    permission_required = "hr.add_leaverequest"

    def get(self, request: HttpRequest) -> HttpResponse:
        """Form."""
        form = LeaveRequestForm(initial={"employee": request.GET.get("employee")})
        return render(request, "hr/leave_form.html", {"form": form})

    def post(self, request: HttpRequest) -> HttpResponse:
        """Save."""
        form = LeaveRequestForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            try:
                services.request_leave(
                    d["employee"],
                    d["leave_type"],
                    d["start_date"],
                    d["end_date"],
                    d["reason"],
                    request.user,
                )
            except DomainError as err:
                form.add_error(None, err.message)
            else:
                messages.success(request, _("Leave request recorded."))
                return redirect("hr:leave-list")
        return render(request, "hr/leave_form.html", {"form": form})


class LeaveDecideView(LoginRequiredMixin, View):
    """Approve or decline (HR approvers or the employee's manager)."""

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Decide and go back."""
        leave = get_object_or_404(
            LeaveRequest.objects.select_related("employee__reports_to"), pk=pk
        )
        if not services.can_decide(request.user, leave):
            raise Http404
        approve = request.POST.get("decision") == "approve"
        try:
            services.decide_leave(leave, approve, request.user, request.POST.get("note", ""))
        except DomainError as err:
            messages.error(request, err.message)
        else:
            messages.success(
                request,
                _("%(name)s’s leave %(result)s.")
                % {"name": leave.employee, "result": _("approved") if approve else _("declined")},
            )
        nxt = request.POST.get("next", "")
        return redirect(
            nxt if nxt.startswith("/") and not nxt.startswith("//") else "hr:leave-list"
        )


# --------------------------------------------------------------------------- payroll (FR-067)


class PayrollListView(ModulePermissionRequiredMixin, ListView):
    """Payroll runs by month."""

    permission_required = ("hr.view_salary", "hr.view_payrollrun")
    template_name = "hr/payroll_list.html"
    paginate_by = PAGE_SIZE

    def get_queryset(self) -> Any:
        """Newest first, each run with its totals summed in the same query."""
        return services.payroll_runs_with_totals()

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """With the month form, the oldest run still waiting, the last paid run and the year's pay."""
        ctx = super().get_context_data(**kwargs)
        year = timezone.localdate().year
        ctx.update(
            {
                "form": PayrollMonthForm(),
                "tones": STATUS_TONE,
                "unpaid_run": services.unpaid_payroll(),
                "last_paid": services.payroll_runs_with_totals()
                .filter(status=PayrollStatus.PAID)
                .first(),
                "year": year,
                "year_paid": services.payroll_paid_in(year),
            }
        )
        return ctx


class PayrollPrepareView(ModulePermissionRequiredMixin, View):
    """Create or recalculate a month's draft payroll."""

    permission_required = ("hr.view_salary", "hr.add_payrollrun")

    def post(self, request: HttpRequest) -> HttpResponse:
        """Prepare and open it."""
        form = PayrollMonthForm(request.POST)
        if not form.is_valid():
            messages.error(request, _("Choose a month."))
            return redirect("hr:payroll-list")
        try:
            run = services.prepare_payroll(form.cleaned_data["month"], request.user)
        except DomainError as err:
            messages.error(request, err.message)
            return redirect("hr:payroll-list")
        messages.success(request, _("%(run)s calculated.") % {"run": run})
        return redirect("hr:payroll-detail", pk=run.pk)


class PayrollDetailView(ModulePermissionRequiredMixin, View):
    """Payslips of a run and its next step."""

    permission_required = ("hr.view_salary", "hr.view_payrollrun")

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Render."""
        run = get_object_or_404(
            PayrollRun.objects.select_related("paid_from", "created_by", "approved_by", "paid_by"),
            pk=pk,
        )
        return render(
            request,
            "hr/payroll_detail.html",
            {
                "run": run,
                "totals": run.totals(),
                "history": history_entries(run),
                # Ten payslips a page; the totals row stays the whole run.
                "slips_page": Paginator(
                    run.payslips.select_related("employee"), PAGE_SIZE
                ).get_page(request.GET.get("page")),
                "accounts": _money_accounts(),
                "expenses": run.expenses.all(),
                "tones": STATUS_TONE,
                "can_approve": request.user.has_perm("hr.approve_payroll"),
            },
        )


class PayrollApproveView(ModulePermissionRequiredMixin, View):
    """Approve: lock the run and book the salary expenses."""

    permission_required = ("hr.view_salary", "hr.approve_payroll")

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Approve with the account the salaries are paid from."""
        from finance.models import MoneyAccount

        run = get_object_or_404(PayrollRun, pk=pk)
        account = MoneyAccount.objects.filter(
            pk=request.POST.get("paid_from") or None, is_active=True
        ).first()
        if account is None:
            messages.error(request, _("Choose the account the salaries are paid from."))
        else:
            try:
                services.approve_payroll(run, account, request.user)
            except DomainError as err:
                messages.error(request, err.message)
            else:
                messages.success(
                    request,
                    _("%(run)s approved; salary expenses booked to Accounts.") % {"run": run},
                )
        nxt = request.POST.get("next", "")
        if nxt.startswith("/") and not nxt.startswith("//"):
            return redirect(nxt)
        return redirect("hr:payroll-detail", pk=run.pk)


class PayrollPaidView(ModulePermissionRequiredMixin, View):
    """Mark paid and send payslips."""

    permission_required = ("hr.view_salary", "hr.approve_payroll")

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Mark paid."""
        run = get_object_or_404(PayrollRun, pk=pk)
        try:
            sent = services.mark_payroll_paid(run, request.user)
        except DomainError as err:
            messages.error(request, err.message)
        else:
            messages.success(
                request,
                _("Marked paid. %(n)s payslip(s) sent to employees with a sign-in.") % {"n": sent},
            )
        nxt = request.POST.get("next", "")
        if nxt.startswith("/") and not nxt.startswith("//"):
            return redirect(nxt)
        return redirect("hr:payroll-detail", pk=run.pk)


class PayslipView(ModulePermissionRequiredMixin, View):
    """Printable payslip (HR)."""

    permission_required = "hr.view_salary"

    def get(self, request: HttpRequest, pk: Any, slip: int) -> HttpResponse:
        """Render."""
        payslip = get_object_or_404(
            Payslip.objects.select_related("run", "employee"), pk=slip, run_id=pk
        )
        return render(request, "hr/payslip.html", _payslip_context(payslip))


def _payslip_context(payslip: Payslip) -> dict[str, Any]:
    from company.models import CompanyProfile

    return {"slip": payslip, "run": payslip.run, "company": CompanyProfile.load()}


# --------------------------------------------------------------------------- self service


class MyHRView(LoginRequiredMixin, View):
    """Check in / out, leave balance and requests, payslips, and team requests for managers."""

    def get(self, request: HttpRequest) -> HttpResponse:
        """Render."""
        employee = services.employee_for(request.user)
        today = timezone.localdate()
        ctx: dict[str, Any] = {"employee": employee, "today": today, "tones": STATUS_TONE}
        if employee is not None:
            ctx.update(
                {
                    "record": AttendanceRecord.objects.filter(
                        employee=employee, date=today
                    ).first(),
                    "balances": services.leave_balances(employee),
                    "leaves_page": Paginator(
                        employee.leave_requests.select_related("leave_type"), PAGE_SIZE
                    ).get_page(request.GET.get("leave_page")),
                    "slips_page": Paginator(
                        employee.payslips.select_related("run")
                        .filter(run__status=PayrollStatus.PAID)
                        .order_by("-run__month"),
                        PAGE_SIZE,
                    ).get_page(request.GET.get("slips_page")),
                    "form": LeaveRequestForm(employee=employee),
                    "team_requests": LeaveRequest.objects.filter(
                        status=LeaveStatus.PENDING, employee__reports_to=employee
                    ).select_related("employee", "leave_type"),
                    "progress": services.target_progress(employee, today),
                }
            )
        return render(request, "hr/my_hr.html", ctx)


class MyCheckView(LoginRequiredMixin, View):
    """Mobile check-in / check-out."""

    def post(self, request: HttpRequest) -> HttpResponse:
        """`action=in|out`."""
        action = "out" if request.POST.get("action") == "out" else "in"
        try:
            record = services.self_check(request.user, action)
        except DomainError as err:
            messages.error(request, err.message)
        else:
            if action == "in":
                text = _("Checked in at %(t)s.") % {"t": record.check_in.strftime("%H:%M")}
                if record.is_late:
                    text += " " + _("That is after your shift start, so today is marked late.")
            else:
                text = _("Checked out at %(t)s.") % {"t": record.check_out.strftime("%H:%M")}
            messages.success(request, text)
        return redirect("hr:me")


class MyLeaveRequestView(LoginRequiredMixin, View):
    """Ask for leave."""

    def post(self, request: HttpRequest) -> HttpResponse:
        """Validate and file."""
        employee = services.employee_for(request.user)
        if employee is None:
            raise Http404
        form = LeaveRequestForm(request.POST, employee=employee)
        if form.is_valid():
            d = form.cleaned_data
            try:
                services.request_leave(
                    employee,
                    d["leave_type"],
                    d["start_date"],
                    d["end_date"],
                    d["reason"],
                    request.user,
                )
            except DomainError as err:
                messages.error(request, err.message)
            else:
                messages.success(request, _("Leave request sent for approval."))
        else:
            for errors in form.errors.values():
                for error in errors:
                    messages.error(request, str(error))
        return redirect("hr:me")


class MyLeaveCancelView(LoginRequiredMixin, View):
    """Withdraw one's own request."""

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Cancel."""
        employee = services.employee_for(request.user)
        leave = get_object_or_404(LeaveRequest, pk=pk, employee=employee) if employee else None
        if leave is None:
            raise Http404
        try:
            services.cancel_leave(leave, request.user)
        except DomainError as err:
            messages.error(request, err.message)
        else:
            messages.success(request, _("Leave request cancelled."))
        return redirect("hr:me")


class MyPayslipView(LoginRequiredMixin, View):
    """One's own paid payslip."""

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Render."""
        employee = services.employee_for(request.user)
        if employee is None:
            raise Http404
        payslip = get_object_or_404(
            Payslip.objects.select_related("run", "employee"),
            pk=pk,
            employee=employee,
            run__status=PayrollStatus.PAID,
        )
        return render(request, "hr/payslip.html", _payslip_context(payslip))


# --------------------------------------------------------------------------- settings


class LeaveTypeListView(SettingsListView):
    """Leave types."""

    model = LeaveType
    permission_required = "hr.view_leavetype"
    rows_template = "hr/settings/_leave_type_rows.html"
    title = _("Leave types")
    intro = _("The kinds of leave staff can ask for, and how many days each person gets a year.")
    create_label = _("Add leave type")
    empty_text = _("No leave types yet. Add annual and sick leave first.")
    empty_icon = "calendar2-x"
    columns = [
        (_("Name"), "name"),
        (_("Days per year"), "days_per_year"),
        (_("Paid"), "is_paid"),
        (_("Active"), "is_active"),
    ]
    create_url_name = "hr:leavetype-new"
    create_perm = "hr.add_leavetype"
    edit_url_name = "hr:leavetype-edit"


class _LeaveTypeForm:
    """Shared wording of the leave type forms."""

    model = LeaveType
    form_class = LeaveTypeForm
    fields_template = "hr/settings/_leave_type_fields.html"
    help_template = "hr/settings/_leave_type_help.html"
    list_url_name = "hr:leavetype-list"


class LeaveTypeCreateView(_LeaveTypeForm, SettingsCreateView):
    """Add a leave type."""

    permission_required = "hr.add_leavetype"
    title = _("New leave type")
    submit_label = _("Add leave type")


class LeaveTypeUpdateView(_LeaveTypeForm, SettingsUpdateView):
    """Edit a leave type."""

    permission_required = "hr.change_leavetype"
    title = _("Leave type")


class HRPolicyView(ModulePermissionRequiredMixin, View):
    """Attendance and payroll rules."""

    permission_required = "hr.change_hrpolicy"

    def _render(self, request: HttpRequest, form: HRPolicyForm) -> HttpResponse:
        from django.urls import reverse

        return render(
            request,
            "includes/settings_form.html",
            {
                "form": form,
                "title": _("HR policy"),
                "back_url": reverse("hr:overview"),
                "fields_template": "hr/settings/_policy_fields.html",
                "help_template": "hr/settings/_policy_help.html",
                "submit_label": _("Save policy"),
            },
        )

    def get(self, request: HttpRequest) -> HttpResponse:
        """Form."""
        return self._render(request, HRPolicyForm(instance=HRPolicy.load()))

    def post(self, request: HttpRequest) -> HttpResponse:
        """Save."""
        form = HRPolicyForm(request.POST, instance=HRPolicy.load())
        if form.is_valid():
            form.save()
            messages.success(request, _("HR policy saved."))
            return redirect("hr:policy")
        return self._render(request, form)
