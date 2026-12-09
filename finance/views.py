"""Expense pages (contracts/routes.md Accounts)."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.db.models import Q
from django.http import FileResponse, Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import ListView

from audit.constants import AuditAction
from audit.services import history_for
from core.constants import PAGE_SIZE
from core.exceptions import DomainError
from core.filters import filter_chips
from core.mixins import ModulePermissionRequiredMixin
from finance import services
from finance.forms import ExpenseForm
from finance.models import Expense, ExpenseCategory, MoneyAccount


def scoped_expense(request: HttpRequest, pk: Any, include_deleted: bool = False) -> Expense:
    """An expense in the user's FINANCE scope."""
    manager = Expense.all_objects if include_deleted else Expense.objects
    return get_object_or_404(
        manager.visible_to(request.user).select_related(
            "category", "paid_from", "branch", "owner", "invoice_line__invoice"
        ),
        pk=pk,
    )


def expense_history(expense: Expense) -> list[dict[str, Any]]:
    """Audit entries shaped for `includes/history_timeline.html`, newest first.

    Only edits list their field changes; a create entry repeats the whole record (with raw ids),
    which the page above already shows.
    """
    entries = []
    for entry in history_for(expense)[:30]:
        changes = ""
        if entry.action == AuditAction.UPDATE:
            changes = "; ".join(
                f"{field.replace('_', ' ').capitalize()}: {pair[0] or '—'} → {pair[1] or '—'}"
                for field, pair in (entry.changes or {}).items()
            )
        entries.append(
            {
                "at": entry.created_at,
                "title": entry.get_action_display(),
                "text": changes,
                "user": entry.actor or _("System"),
            }
        )
    return entries


class ExpenseListView(ModulePermissionRequiredMixin, ListView):
    """Active/deleted tabs, search, filters (as removable chips) and the summary strip."""

    permission_required = "finance.view_expense"
    template_name = "finance/expense_list.html"
    paginate_by = PAGE_SIZE
    # Filters behind the "Filters" toggle; search and the deleted tab sit outside it.
    PANEL_FILTERS = ("start", "end", "category", "account", "receipt")

    def get_queryset(self) -> Any:
        """Scoped and filtered."""
        g = self.request.GET
        manager = Expense.all_objects if g.get("deleted") else Expense.objects
        qs = manager.visible_to(self.request.user).select_related("category", "paid_from", "branch")
        if g.get("deleted"):
            qs = qs.filter(deleted_at__isnull=False)
        for field, key in (
            ("spent_on__gte", "start"),
            ("spent_on__lte", "end"),
            ("branch_id", "branch"),
            ("category_id", "category"),
            ("paid_from_id", "account"),
            ("owner_id", "owner"),
        ):
            if g.get(key):
                qs = qs.filter(**{field: g[key]})
        if g.get("receipt") == "missing":
            qs = qs.filter(receipt="")
        q = (g.get("q") or "").strip()
        if q:
            qs = qs.filter(Q(number__icontains=q) | Q(payee__icontains=q) | Q(note__icontains=q))
        return qs.order_by("-spent_on", "-created_at")

    def _filter_labels(self, categories: Any, accounts: Any) -> list[tuple[str, str]]:
        """(label, query parameter) for each filter in use, for the chips row."""
        g = self.request.GET
        labels: list[tuple[str, str]] = []
        if g.get("q"):
            labels.append((f"“{g['q'].strip()}”", "q"))
        if g.get("start"):
            labels.append((_("From %(d)s") % {"d": g["start"]}, "start"))
        if g.get("end"):
            labels.append((_("To %(d)s") % {"d": g["end"]}, "end"))
        for key, choices in (("category", categories), ("account", accounts)):
            if g.get(key):
                match = next((str(c) for c in choices if str(c.pk) == g[key]), g[key])
                labels.append((match, key))
        if g.get("receipt") == "missing":
            labels.append((_("Without receipt"), "receipt"))
        return labels

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Summary strip, tab counts, filter choices and chips."""
        ctx = super().get_context_data(**kwargs)
        categories = list(ExpenseCategory.objects.all())
        accounts = list(MoneyAccount.objects.all())
        labels = self._filter_labels(categories, accounts)
        today = timezone.localdate()
        ctx.update(
            {
                "summary": services.expense_summary(self.request.user, self.object_list, today),
                "today": today,
                "categories": categories,
                "accounts": accounts,
                "active_filters": filter_chips(self.request, labels),
                "more_filters": sum(1 for _label, key in labels if key in self.PANEL_FILTERS),
            }
        )
        return ctx


class ExpenseCreateView(ModulePermissionRequiredMixin, View):
    """New expense; possible-duplicate warning; "Save and add another"."""

    permission_required = "finance.add_expense"

    def _render(
        self, request: HttpRequest, form: ExpenseForm, duplicates: Any = None, line: Any = None
    ) -> HttpResponse:
        return render(
            request,
            "finance/expense_form.html",
            {"form": form, "duplicates": duplicates, "line": line, "is_new": True},
        )

    def get(self, request: HttpRequest) -> HttpResponse:
        """Form; `?line=<id>` prefills the booking link."""
        line = None
        initial: dict[str, Any] = {"spent_on": timezone.localdate()}
        if request.GET.get("line"):
            from sales.services import line_for_expense

            try:
                line = line_for_expense(request.GET["line"], request.user)
            except DomainError as err:
                raise Http404 from err
            initial["invoice_line"] = line.pk
            booking = ExpenseCategory.objects.filter(
                name="Booking-related costs", is_active=True
            ).first()
            if booking:
                initial["category"] = booking.pk
        return self._render(
            request, ExpenseForm(initial=initial, branch=request.user.branch), line=line
        )

    def post(self, request: HttpRequest) -> HttpResponse:
        """Save."""
        form = ExpenseForm(request.POST, request.FILES, branch=request.user.branch)
        duplicates = None
        if form.is_valid():
            d = form.cleaned_data
            duplicates = services.possible_duplicate_expenses(
                d["spent_on"], d["amount"], d["category"], d.get("payee", "")
            )
            if duplicates.exists() and not d.get("confirm_duplicate"):
                form.add_error(
                    None,
                    _(
                        "Possible duplicate: an expense with the same date, amount, category and payee exists."
                    ),
                )
            else:
                try:
                    expense = services.record_expense(d, d.get("receipt"), request.user)
                except DomainError as err:
                    form.add_error(None, err.message)
                else:
                    messages.success(request, _("Expense %(n)s saved.") % {"n": expense.number})
                    if request.POST.get("add_another"):
                        return redirect("finance:expense-new")
                    return redirect("finance:expense-detail", pk=expense.pk)
        return self._render(request, form, duplicates)


class ExpenseDetailView(ModulePermissionRequiredMixin, View):
    """Detail with receipt, linked line and history."""

    permission_required = "finance.view_expense"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Detail (deleted expenses too, so they can be restored)."""
        expense = scoped_expense(request, pk, include_deleted=True)
        return render(
            request,
            "finance/expense_detail.html",
            {"expense": expense, "history": expense_history(expense)},
        )


class ExpenseEditView(ModulePermissionRequiredMixin, View):
    """Edit (audited)."""

    permission_required = "finance.change_expense"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Form."""
        e = scoped_expense(request, pk)
        initial = {
            "spent_on": e.spent_on,
            "category": e.category_id,
            "amount": e.amount,
            "paid_from": e.paid_from_id,
            "payee": e.payee,
            "note": e.note,
            "invoice_line": e.invoice_line_id,
        }
        return render(
            request,
            "finance/expense_form.html",
            {"form": ExpenseForm(initial=initial, editing=e), "expense": e, "line": e.invoice_line},
        )

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Save."""
        e = scoped_expense(request, pk)
        form = ExpenseForm(request.POST, request.FILES, editing=e)
        if form.is_valid():
            try:
                services.update_expense(
                    e,
                    {
                        k: v
                        for k, v in form.cleaned_data.items()
                        if k not in ("line_query", "confirm_duplicate")
                    },
                    request.user,
                )
            except DomainError as err:
                form.add_error(None, err.message)
            else:
                messages.success(request, _("Expense updated."))
                return redirect("finance:expense-detail", pk=e.pk)
        return render(
            request,
            "finance/expense_form.html",
            {"form": form, "expense": e, "line": e.invoice_line},
        )


class ExpenseDeleteView(ModulePermissionRequiredMixin, View):
    """Soft delete."""

    permission_required = "finance.delete_expense"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Delete."""
        services.delete_expense(scoped_expense(request, pk), request.user)
        messages.success(request, _("Expense deleted. It can be restored."))
        return redirect("finance:expense-list")


class ExpenseRestoreView(ModulePermissionRequiredMixin, View):
    """Restore a deleted expense."""

    permission_required = "finance.delete_expense"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Restore."""
        expense = scoped_expense(request, pk, include_deleted=True)
        services.restore_expense(expense, request.user)
        messages.success(request, _("Expense restored."))
        return redirect("finance:expense-detail", pk=expense.pk)


class ReceiptView(ModulePermissionRequiredMixin, View):
    """Private receipt file."""

    permission_required = "finance.view_expense"

    def get(self, request: HttpRequest, pk: Any) -> FileResponse:
        """File."""
        expense = scoped_expense(request, pk, include_deleted=True)
        if not expense.receipt:
            raise Http404
        response = FileResponse(expense.receipt.open("rb"))
        response["Cache-Control"] = "private, no-store"
        return response
