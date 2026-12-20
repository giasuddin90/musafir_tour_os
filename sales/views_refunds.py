"""Refunds list and page, approve, reject and customer pay-out (contracts/routes.md Sales)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.contrib import messages
from django.db.models import Q
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views import View
from django.views.generic import ListView

from core.constants import PAGE_SIZE
from core.exceptions import DomainError
from core.http import redirect_to_next
from core.mixins import ModulePermissionRequiredMixin
from customers.models import Customer
from sales import services
from sales.constants import (
    CUSTOMER_METHOD_ICONS,
    CustomerSettlement,
    RefundStatus,
    VendorRefundStatus,
)
from sales.forms import PayoutForm, RejectForm
from sales.models import Invoice, LineRefund
from sales.querysets import refund_summary

# The queues the figure cards and the status filter pick, beside the plain statuses.
QUEUES: dict[str, Q] = {
    "REQUESTED": Q(status=RefundStatus.REQUESTED),
    "TO_SETTLE": Q(status=RefundStatus.APPROVED, customer_settlement=CustomerSettlement.PENDING),
    "VENDOR_PENDING": Q(vendor_refund_status=VendorRefundStatus.PENDING),
    "APPROVED": Q(status=RefundStatus.APPROVED),
    "REJECTED": Q(status=RefundStatus.REJECTED),
}
STATUS_CHOICES = [
    ("REQUESTED", gettext_lazy("Awaiting approval")),
    ("TO_SETTLE", gettext_lazy("To settle with the customer")),
    ("VENDOR_PENDING", gettext_lazy("Due from the vendor")),
    ("APPROVED", gettext_lazy("Approved")),
    ("REJECTED", gettext_lazy("Rejected")),
]


def scoped_refunds(user: Any) -> Any:
    """Refunds on invoices the user can see."""
    return LineRefund.objects.filter(
        line__invoice__in=Invoice.objects.visible_to(user)
    ).select_related("line__invoice__customer", "requested_by", "approved_by", "line__vendor")


class RefundListView(ModulePermissionRequiredMixin, ListView):
    """Refunds in scope, with queue figure cards, a filter bar and directory rows."""

    permission_required = "sales.view_linerefund"
    template_name = "sales/refunds/refund_list.html"
    paginate_by = PAGE_SIZE

    def _dates(self) -> tuple[dt.date | None, dt.date | None]:
        """The requested from / to filters; a date that doesn't parse is ignored."""
        found = []
        for key in ("date_from", "date_to"):
            try:
                found.append(parse_date(self.request.GET.get(key, "")))
            except ValueError:
                found.append(None)
        return found[0], found[1]

    def _status(self) -> str:
        """The queue or status in use, or "" for every refund."""
        status = self.request.GET.get("status", "")
        return status if status in QUEUES else ""

    def get_queryset(self) -> Any:
        """Search by invoice, customer, service or reason; filter by queue and request date."""
        qs = scoped_refunds(self.request.user)
        status = self._status()
        if status:
            qs = qs.filter(QUEUES[status])
        date_from, date_to = self._dates()
        if date_from:
            qs = qs.filter(created_at__date__gte=date_from)
        if date_to:
            qs = qs.filter(created_at__date__lte=date_to)
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(line__invoice__number__icontains=q)
                | Q(line__invoice__customer__name__icontains=q)
                | Q(line__description__icontains=q)
                | Q(reason__icontains=q)
            )
        return qs

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Figure cards, filter choices and where the row menu sends you back to."""
        ctx = super().get_context_data(**kwargs)
        g = self.request.GET
        ctx.update(
            {
                "summary": refund_summary(scoped_refunds(self.request.user)),
                "status": self._status(),
                "statuses": STATUS_CHOICES,
                "filtered": any(g.get(k) for k in ("q", "status", "date_from", "date_to")),
                "here": self.request.get_full_path(),
            }
        )
        return ctx


class RefundDetailView(ModulePermissionRequiredMixin, View):
    """One refund: details and history, figure cards, refund notes and what to do next."""

    permission_required = "sales.view_linerefund"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Detail."""
        refund = get_object_or_404(
            scoped_refunds(request.user).select_related("vendor_refund_account"), pk=pk
        )
        payouts = list(refund.payouts.select_related("paying_account", "paid_by"))
        return render(
            request,
            "sales/refunds/refund_detail.html",
            {
                "refund": refund,
                "invoice": refund.line.invoice,
                "customer": refund.line.invoice.customer,
                "figures": services.refund_figures(refund),
                "payouts": [
                    {"payout": p, "icon": CUSTOMER_METHOD_ICONS.get(p.method, "cash-coin")}
                    for p in payouts
                ],
                "paid_out": sum((p.amount for p in payouts), Decimal("0")),
                "history": refund_history(refund, payouts),
                "reject_form": RejectForm(),
                "can_decide": refund.status == RefundStatus.REQUESTED
                and request.user.has_perm("sales.approve_refund"),
            },
        )


def refund_history(refund: LineRefund, payouts: list[Any]) -> list[dict[str, Any]]:
    """Newest first: requested, approved or rejected, settled with customer and vendor, paid out.

    Built from the refund's audit trail (who did what and when) and its refund notes.
    """
    from audit.constants import AuditAction
    from audit.services import history_for

    entries: list[dict[str, Any]] = []
    requested = False
    for entry in history_for(refund):
        changes = entry.changes or {}
        new = {name: (value or [None, None])[-1] for name, value in changes.items()}
        title, text = "", ""
        if entry.action in (AuditAction.CREATE, AuditAction.REFUND_REQUEST):
            if requested:
                continue
            requested = True
            title, text = _("Refund requested"), refund.reason
        elif entry.action == AuditAction.REFUND_APPROVE:
            title = _("Refund approved")
        elif entry.action == AuditAction.REFUND_REJECT:
            title, text = _("Refund rejected"), refund.rejected_reason
        elif new.get("customer_settlement") == CustomerSettlement.KEPT_AS_CREDIT:
            title = _("Kept as customer credit")
        elif new.get("vendor_refund_status") in (
            VendorRefundStatus.RECEIVED,
            VendorRefundStatus.ADJUSTED,
        ):
            title = _("Settled with the vendor")
        if title:
            entries.append(
                {"at": entry.created_at, "title": title, "text": text, "user": entry.actor}
            )
    for payout in payouts:
        entries.append(
            {
                "at": payout.created_at,
                "title": _("Paid out to the customer"),
                "text": payout.number,
                "user": payout.paid_by,
            }
        )
    return sorted(entries, key=lambda e: e["at"], reverse=True)


class ApproveRefundView(ModulePermissionRequiredMixin, View):
    """POST approve; back to `next` (the refund page or the list), else the list."""

    permission_required = "sales.approve_refund"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Approve."""
        refund = get_object_or_404(scoped_refunds(request.user), pk=pk)
        try:
            services.approve_refund(refund, request.user)
            messages.success(
                request, _("Refund approved; the customer refund is now customer credit.")
            )
        except DomainError as err:
            messages.error(request, err.message)
        return redirect_to_next(request, "sales:refund-list")


class RejectRefundView(ModulePermissionRequiredMixin, View):
    """POST reject; back to `next`, else the list."""

    permission_required = "sales.approve_refund"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Reject."""
        refund = get_object_or_404(scoped_refunds(request.user), pk=pk)
        try:
            services.reject_refund(refund, request.POST.get("reason", ""), request.user)
            messages.success(request, _("Refund rejected."))
        except DomainError as err:
            messages.error(request, err.message)
        return redirect_to_next(request, "sales:refund-list")


class _PayoutBase(ModulePermissionRequiredMixin, View):
    permission_required = "sales.add_customerrefundpayout"

    def _render(
        self, request: HttpRequest, customer: Customer, form: PayoutForm, refund: LineRefund | None
    ) -> HttpResponse:
        return render(
            request,
            "sales/refunds/payout_form.html",
            {
                "customer": customer,
                "form": form,
                "refund": refund,
                "credit": services.customer_credit(customer),
                # Cancel goes back where the form was opened from: the refund, else the customer.
                "cancel_url": (
                    reverse("sales:refund-detail", args=[refund.pk])
                    if refund
                    else reverse("customers:detail", args=[customer.pk])
                ),
            },
        )

    def _save(
        self, request: HttpRequest, customer: Customer, refund: LineRefund | None
    ) -> HttpResponse:
        form = PayoutForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            try:
                payout = services.pay_out_customer_refund(
                    customer, d["amount"], d, request.user, refund
                )
            except DomainError as err:
                form.add_error(None, err.message)
            else:
                messages.success(request, _("Paid out. Refund note %(n)s.") % {"n": payout.number})
                return redirect("sales:refund-note-print", pk=payout.pk)
        return self._render(request, customer, form, refund)


class RefundPayoutView(_PayoutBase):
    """`/refunds/<uuid>/pay-out/` — or keep as credit."""

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Form."""
        refund = get_object_or_404(scoped_refunds(request.user), pk=pk, status="APPROVED")
        customer = refund.line.invoice.customer
        initial = {
            "amount": refund.customer_refund_amount,
            "paid_on": timezone.localdate(),
            "method": "CASH",
        }
        return self._render(request, customer, PayoutForm(initial=initial), refund)

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Pay out, or keep as credit."""
        refund = get_object_or_404(scoped_refunds(request.user), pk=pk, status="APPROVED")
        if request.POST.get("keep_as_credit"):
            services.keep_refund_as_credit(refund, request.user)
            messages.success(request, _("Kept as customer credit."))
            return redirect("sales:refund-detail", pk=refund.pk)
        return self._save(request, refund.line.invoice.customer, refund)


class CreditPayoutView(_PayoutBase):
    """`/customers/<uuid>/credit/pay-out/` — pay out general customer credit."""

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Form."""
        customer = get_object_or_404(Customer.objects.visible_to(request.user), pk=pk)
        credit = services.customer_credit(customer)
        if credit <= 0:
            raise Http404
        return self._render(
            request,
            customer,
            PayoutForm(
                initial={"amount": credit, "paid_on": timezone.localdate(), "method": "CASH"}
            ),
            None,
        )

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Pay out."""
        customer = get_object_or_404(Customer.objects.visible_to(request.user), pk=pk)
        return self._save(request, customer, None)
