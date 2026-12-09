"""Refunds list, approve, reject and customer pay-out (contracts/routes.md Sales)."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View

from core.constants import PAGE_SIZE
from core.exceptions import DomainError
from core.mixins import ModulePermissionRequiredMixin
from customers.models import Customer
from sales import services
from sales.forms import PayoutForm, RejectForm
from sales.models import Invoice, LineRefund
from sales.querysets import refund_summary


def scoped_refunds(user: Any) -> Any:
    """Refunds on invoices the user can see."""
    return LineRefund.objects.filter(
        line__invoice__in=Invoice.objects.visible_to(user)
    ).select_related("line__invoice__customer", "requested_by", "approved_by", "line__vendor")


class RefundListView(ModulePermissionRequiredMixin, View):
    """Refunds waiting for approval; vendor refunds pending; customer refunds to settle."""

    permission_required = "sales.view_linerefund"

    def get(self, request: HttpRequest) -> HttpResponse:
        """List."""
        status = request.GET.get("status", "REQUESTED")
        qs = scoped_refunds(request.user)
        if status == "VENDOR_PENDING":
            qs = qs.filter(vendor_refund_status="PENDING")
        elif status == "TO_SETTLE":
            qs = qs.filter(status="APPROVED", customer_settlement="PENDING")
        elif status:
            qs = qs.filter(status=status)
        page = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))
        return render(
            request,
            "sales/refunds/refund_list.html",
            {
                "page_obj": page,
                "status": status,
                "summary": refund_summary(scoped_refunds(request.user)),
                "reject_form": RejectForm(),
            },
        )


class ApproveRefundView(ModulePermissionRequiredMixin, View):
    """POST approve."""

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
        return redirect("sales:refund-list")


class RejectRefundView(ModulePermissionRequiredMixin, View):
    """POST reject."""

    permission_required = "sales.approve_refund"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Reject."""
        refund = get_object_or_404(scoped_refunds(request.user), pk=pk)
        try:
            services.reject_refund(refund, request.POST.get("reason", ""), request.user)
            messages.success(request, _("Refund rejected."))
        except DomainError as err:
            messages.error(request, err.message)
        return redirect("sales:refund-list")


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
            return redirect("sales:refund-list")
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
