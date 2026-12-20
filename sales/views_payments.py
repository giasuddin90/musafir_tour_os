"""Customer payments: record (allocations, credit, opening balance), list, detail, receipt print."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.contrib import messages
from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import ListView

from core.constants import PAGE_SIZE
from core.exceptions import DomainError
from core.mixins import ModulePermissionRequiredMixin
from customers.models import Customer
from sales import services
from sales.amounts import unapplied_amount
from sales.constants import CUSTOMER_METHOD_ICONS, CustomerPaymentMethod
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
        selected = request.GET.get("invoice") or request.POST.get("invoice") or ""
        # What each "apply" box shows: what was typed, else the chosen invoice's balance.
        alloc_rows = [
            {
                "invoice": inv,
                "value": request.POST.get(
                    f"alloc_{inv.pk}",
                    inv.balance_due if request.method == "GET" and str(inv.pk) == selected else "",
                ),
            }
            for inv in invoices
        ]
        return {
            "customer": customer,
            "invoices": invoices,
            "alloc_rows": alloc_rows,
            "opening_value": request.POST.get("alloc_opening", ""),
            "owed": sum((i.balance_due for i in invoices), Decimal("0")),
            "opening": opening,
            "opening_due": services.opening_outstanding(opening) if opening else 0,
            "credit": services.customer_credit(customer),
            "selected_invoice": selected,
            # Cancel goes back where the form was opened from: the invoice, else the customer.
            "cancel_url": (
                reverse("sales:invoice-detail", args=[selected])
                if any(str(i.pk) == selected for i in invoices)
                else reverse("customers:detail", args=[customer.pk])
            ),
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
    """Payments in scope, with figure cards, a filter bar and directory rows."""

    permission_required = "sales.view_payment"
    template_name = "sales/payments/payment_list.html"
    paginate_by = PAGE_SIZE

    def _dates(self) -> tuple[dt.date | None, dt.date | None]:
        """The received from / to filters; a date that doesn't parse is ignored."""
        g = self.request.GET
        found = []
        for key in ("date_from", "date_to"):
            try:
                found.append(parse_date(g.get(key, "")))
            except ValueError:
                found.append(None)
        return found[0], found[1]

    def get_queryset(self) -> Any:
        """Search by number, customer or reference; filter by method, account and dates."""
        g = self.request.GET
        qs = (
            Payment.objects.visible_to(self.request.user)
            .select_related("customer", "receiving_account")
            .prefetch_related("allocations__invoice")
        )
        method = g.get("method", "")
        if method in CustomerPaymentMethod.values:
            qs = qs.filter(method=method)
        account = g.get("account", "")
        if account.isdigit():
            qs = qs.filter(receiving_account_id=account)
        date_from, date_to = self._dates()
        if date_from:
            qs = qs.filter(received_on__gte=date_from)
        if date_to:
            qs = qs.filter(received_on__lte=date_to)
        q = g.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(number__icontains=q) | Q(customer__name__icontains=q) | Q(reference__icontains=q)
            )
        return qs

    def _range_on(self, today: dt.date) -> str:
        """Which figure card's date range is the filter in use: today, week, month or ""."""
        g = self.request.GET
        if g.get("date_to") != today.isoformat():
            return ""
        starts = {
            "today": today,
            "week": today - dt.timedelta(days=6),
            "month": today.replace(day=1),
        }
        for key, start in starts.items():
            if g.get("date_from") == start.isoformat():
                return key
        return ""

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Figure cards, filter choices and one row per payment with where it went."""
        ctx = super().get_context_data(**kwargs)
        g = self.request.GET
        today = timezone.localdate()
        ctx.update(
            {
                "summary": payment_summary(Payment.objects.visible_to(self.request.user), today),
                "methods": CustomerPaymentMethod.choices,
                "accounts": PaymentForm.base_fields["receiving_account"].queryset,  # type: ignore[attr-defined]
                "today": today,
                "week_start": today - dt.timedelta(days=6),
                "month_start": today.replace(day=1),
                "range_on": self._range_on(today),
                "filtered": any(
                    g.get(k) for k in ("q", "method", "account", "date_from", "date_to")
                ),
                "rows": [payment_row(p) for p in ctx["page_obj"].object_list],
            }
        )
        return ctx


def payment_row(payment: Payment) -> dict[str, Any]:
    """A payment with its method icon, the invoices it paid and what was kept as credit.

    Reads the prefetched allocations, so a page of rows costs no extra queries.
    """
    allocations = list(payment.allocations.all())
    return {
        "payment": payment,
        "icon": CUSTOMER_METHOD_ICONS.get(payment.method, "cash-coin"),
        "invoices": [a.invoice for a in allocations if a.invoice_id],
        "opening": any(a.opening_balance_id for a in allocations),
        "unapplied": unapplied_amount(payment),
    }


class PaymentDetailView(ModulePermissionRequiredMixin, View):
    """One payment: details and history, figure cards, where it went, and sending the receipt."""

    permission_required = "sales.view_payment"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Detail."""
        payment = get_object_or_404(
            Payment.objects.visible_to(request.user)
            .select_related("customer", "receiving_account", "received_by")
            .prefetch_related("allocations__invoice"),
            pk=pk,
        )
        row = payment_row(payment)
        allocations = list(payment.allocations.all())
        return render(
            request,
            "sales/payments/payment_detail.html",
            {
                **row,
                "allocations": allocations,
                "applied": payment.amount - row["unapplied"],
                "history": payment_history(payment),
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


def payment_history(payment: Payment) -> list[dict[str, Any]]:
    """Newest first: when the payment was recorded and when its receipt link was last sent.

    Payments never change once saved, so the audit trail holds only their creation; the link
    time is stamped on the payment itself without an audit entry.
    """
    from audit.constants import AuditAction
    from audit.services import history_for

    entries: list[dict[str, Any]] = [
        {
            "at": e.created_at,
            "title": _("Payment recorded"),
            "text": payment.number,
            "user": e.actor,
        }
        for e in history_for(payment).filter(action=AuditAction.CREATE)[:1]
    ]
    if payment.share_token_issued_at:
        entries.insert(
            0,
            {
                "at": payment.share_token_issued_at,
                "title": _("Receipt link sent to the customer"),
                "text": "",
                "user": None,
            },
        )
    return entries


class ReceiptPrintView(ModulePermissionRequiredMixin, View):
    """Printable receipt."""

    permission_required = "sales.view_payment"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Print."""
        payment = get_object_or_404(
            Payment.objects.visible_to(request.user).select_related("customer"), pk=pk
        )
        return render(
            request,
            "sales/print/receipt.html",
            {
                "payment": payment,
                "allocations": payment.allocations.select_related("invoice"),
            },
        )


class RefundNotePrintView(ModulePermissionRequiredMixin, View):
    """Printable refund note."""

    permission_required = "sales.view_payment"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Print (scope via the customer)."""
        payout = get_object_or_404(
            CustomerRefundPayout.objects.select_related("customer", "refund__line__invoice"),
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
            {"payout": payout},
        )


__all__ = ["DomainError"]
