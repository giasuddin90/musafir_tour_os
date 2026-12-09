"""Customer payments: record (allocations, credit, opening balance), list, detail, receipt print."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.contrib import messages
from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import ListView

from core.constants import PAGE_SIZE
from core.exceptions import DomainError
from core.mixins import ModulePermissionRequiredMixin
from customers.models import Customer
from sales import services
from sales.amounts import unapplied_amount
from sales.constants import CustomerPaymentMethod
from sales.forms import PaymentForm
from sales.models import CustomerRefundPayout, Invoice, Payment
from sales.querysets import payment_summary


class PaymentCreateView(ModulePermissionRequiredMixin, View):
    """`/payments/new/?customer=<uuid>&invoice=<uuid>`."""

    permission_required = "sales.add_payment"

    def _context(self, request: HttpRequest) -> dict[str, Any]:
        cid = request.GET.get("customer") or request.POST.get("customer")
        customer = get_object_or_404(Customer.objects.visible_to(request.user), pk=cid)
        invoices = [
            i
            for i in Invoice.objects.filter(customer=customer, state="CONFIRMED")
            .with_totals()
            .order_by("issue_date")
            if i.balance_due > 0
        ]
        opening = (
            getattr(customer, "opening_balance", None)
            if hasattr(customer, "opening_balance")
            else None
        )
        from customers.models import CustomerOpeningBalance

        opening = CustomerOpeningBalance.objects.filter(
            customer=customer, direction="CUSTOMER_OWES"
        ).first()
        return {
            "customer": customer,
            "invoices": invoices,
            "owed": sum((i.balance_due for i in invoices), Decimal("0")),
            "opening": opening,
            "opening_due": services.opening_outstanding(opening) if opening else 0,
            "credit": services.customer_credit(customer),
            "selected_invoice": request.GET.get("invoice", ""),
        }

    def get(self, request: HttpRequest) -> HttpResponse:
        """Form; the chosen invoice's balance is prefilled."""
        ctx = self._context(request)
        initial = {"received_on": timezone.localdate(), "method": "CASH"}
        for inv in ctx["invoices"]:
            if str(inv.pk) == ctx["selected_invoice"]:
                initial["amount"] = inv.balance_due
        return render(
            request,
            "sales/payments/payment_form.html",
            {**ctx, "form": PaymentForm(initial=initial)},
        )

    def post(self, request: HttpRequest) -> HttpResponse:
        """Record."""
        ctx = self._context(request)
        form = PaymentForm(request.POST)
        duplicates: list[dict[str, Any]] = []
        if form.is_valid():
            d = form.cleaned_data
            duplicates = services.possible_duplicate_payments(d["method"], d.get("reference", ""))
            if duplicates and not d.get("confirm_duplicate"):
                form.add_error(
                    "reference",
                    _(
                        "Possible duplicate: this reference was already recorded. Tick the box to save anyway."
                    ),
                )
            else:
                allocations = []
                for inv in ctx["invoices"]:
                    value = request.POST.get(f"alloc_{inv.pk}")
                    if value:
                        allocations.append({"invoice": inv, "amount": value})
                if ctx["opening"] and request.POST.get("alloc_opening"):
                    allocations.append(
                        {"opening_balance": ctx["opening"], "amount": request.POST["alloc_opening"]}
                    )
                if (
                    not allocations
                    and len(ctx["invoices"]) == 1
                    and d["method"] != "CUSTOMER_CREDIT"
                ):
                    only = ctx["invoices"][0]
                    allocations = [{"invoice": only, "amount": min(d["amount"], only.balance_due)}]
                try:
                    payment = services.record_payment(ctx["customer"], d, allocations, request.user)
                except (DomainError, ValueError) as err:
                    form.add_error(None, getattr(err, "message", str(err)))
                else:
                    messages.success(
                        request, _("Payment recorded. Receipt %(n)s.") % {"n": payment.number}
                    )
                    return redirect("sales:payment-detail", pk=payment.pk)
        return render(
            request,
            "sales/payments/payment_form.html",
            {**ctx, "form": form, "duplicates": duplicates},
        )


class PaymentListView(ModulePermissionRequiredMixin, ListView):
    """Payments in scope."""

    permission_required = "sales.view_payment"
    template_name = "sales/payments/payment_list.html"
    paginate_by = PAGE_SIZE

    def get_queryset(self) -> Any:
        """Search by number, customer or reference; filter by method."""
        qs = Payment.objects.visible_to(self.request.user).select_related(
            "customer", "receiving_account"
        )
        method = self.request.GET.get("method", "")
        if method in CustomerPaymentMethod.values:
            qs = qs.filter(method=method)
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(number__icontains=q) | Q(customer__name__icontains=q) | Q(reference__icontains=q)
            )
        return qs

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Summary strip and method tabs."""
        ctx = super().get_context_data(**kwargs)
        g = self.request.GET
        ctx.update(
            {
                "summary": payment_summary(
                    Payment.objects.visible_to(self.request.user), timezone.localdate()
                ),
                "methods": CustomerPaymentMethod.choices,
                "filtered": bool(g.get("q") or g.get("method")),
            }
        )
        return ctx


class PaymentDetailView(ModulePermissionRequiredMixin, View):
    """One payment with allocations."""

    permission_required = "sales.view_payment"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Detail."""
        payment = get_object_or_404(
            Payment.objects.visible_to(request.user).select_related(
                "customer", "receiving_account", "received_by", "branch"
            ),
            pk=pk,
        )
        allocations = list(payment.allocations.select_related("invoice"))
        return render(
            request,
            "sales/payments/payment_detail.html",
            {
                "payment": payment,
                "allocations": allocations,
                "unapplied": unapplied_amount(payment),
            },
        )

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Share the receipt."""
        payment = get_object_or_404(Payment.objects.visible_to(request.user), pk=pk)
        channels = [c for c in ("WHATSAPP", "SMS", "EMAIL") if request.POST.get(c.lower())] or [
            "WHATSAPP"
        ]
        services.share_document(payment, channels, request.user)
        messages.success(request, _("Receipt shared."))
        return redirect("sales:payment-detail", pk=payment.pk)


class ReceiptPrintView(ModulePermissionRequiredMixin, View):
    """Printable receipt."""

    permission_required = "sales.view_payment"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Print."""
        payment = get_object_or_404(
            Payment.objects.visible_to(request.user).select_related("customer", "branch"), pk=pk
        )
        return render(
            request,
            "sales/print/receipt.html",
            {
                "payment": payment,
                "branch": payment.branch,
                "allocations": payment.allocations.select_related("invoice"),
            },
        )


class RefundNotePrintView(ModulePermissionRequiredMixin, View):
    """Printable refund note."""

    permission_required = "sales.view_payment"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Print (scope via the customer)."""
        payout = get_object_or_404(
            CustomerRefundPayout.objects.select_related(
                "customer", "branch", "refund__line__invoice"
            ),
            pk=pk,
        )
        allowed = (
            payout.paid_by_id == request.user.pk
            or Customer.objects.visible_to(request.user).filter(pk=payout.customer_id).exists()
            or Invoice.objects.visible_to(request.user)
            .filter(customer_id=payout.customer_id)
            .exists()
        )
        if not allowed:
            from django.http import Http404

            raise Http404
        return render(
            request,
            "sales/print/refund_note.html",
            {"payout": payout, "branch": payout.branch},
        )


__all__ = ["DomainError"]
