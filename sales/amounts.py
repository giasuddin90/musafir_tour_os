"""Derived amounts for one invoice or line, in Python (research R14–R16).

The same rules are expressed as SQL annotations in `sales/querysets.py`; tests check both agree.
Nothing here is stored.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.utils import timezone

from core.money import ZERO
from sales.constants import InvoiceState, InvoiceStatus, LineStatus, RefundStatus


@dataclass(frozen=True)
class LineAmounts:
    """Derived figures of one line."""

    line_total: Decimal
    reissue_charges: Decimal
    reissue_vat: Decimal
    reissue_vendor_cost: Decimal
    current_total: Decimal
    current_gross: Decimal
    current_vendor_cost: Decimal
    revenue_reversed: Decimal
    vat_reversed: Decimal
    vendor_refund: Decimal
    linked_expenses: Decimal
    profit: Decimal
    status: str
    approved_refund: Any
    requested_refund: Any


def _linked_expenses(line: Any) -> Decimal:
    manager = getattr(line, "expenses", None)
    if manager is None:  # pragma: no cover - the finance app is always installed
        return ZERO
    return sum((e.amount for e in manager.all() if e.deleted_at is None), ZERO)


def line_amounts(line: Any) -> LineAmounts:
    """All derived amounts for one line (uses prefetched reissues/refunds when present)."""
    reissues = list(line.reissues.all())
    refunds = list(line.refunds.all())
    approved = next((r for r in refunds if r.status == RefundStatus.APPROVED), None)
    requested = next((r for r in refunds if r.status == RefundStatus.REQUESTED), None)
    line_total = Decimal(line.quantity) * line.unit_price - line.discount
    reissue_charges = sum((r.customer_charge for r in reissues), ZERO)
    reissue_vat = sum((r.vat_amount for r in reissues), ZERO)
    reissue_cost = sum((r.vendor_cost for r in reissues), ZERO)
    current_total = line_total + reissue_charges
    current_gross = current_total + line.vat_amount + reissue_vat
    current_cost = (line.vendor_cost or ZERO) + reissue_cost
    revenue_reversed = approved.revenue_reversed if approved else ZERO
    vat_reversed = approved.vat_reversed if approved else ZERO
    vendor_refund = approved.vendor_refund_amount if approved else ZERO
    expenses = _linked_expenses(line)
    state = line.invoice.state
    if state == InvoiceState.CANCELLED:
        profit = -(line.vendor_cancellation_charge or ZERO) - expenses
    else:
        profit = (current_total - revenue_reversed) - (current_cost - vendor_refund) - expenses
    if state == InvoiceState.DRAFT:
        status = LineStatus.DRAFT
    elif state == InvoiceState.CANCELLED:
        status = LineStatus.CANCELLED
    elif approved:
        status = LineStatus.REFUNDED
    elif requested:
        status = LineStatus.REFUND_PENDING
    elif reissues:
        status = LineStatus.REISSUED
    else:
        status = LineStatus.CONFIRMED
    return LineAmounts(
        line_total=line_total,
        reissue_charges=reissue_charges,
        reissue_vat=reissue_vat,
        reissue_vendor_cost=reissue_cost,
        current_total=current_total,
        current_gross=current_gross,
        current_vendor_cost=current_cost,
        revenue_reversed=revenue_reversed,
        vat_reversed=vat_reversed,
        vendor_refund=vendor_refund,
        linked_expenses=expenses,
        profit=profit,
        status=str(status),
        approved_refund=approved,
        requested_refund=requested,
    )


@dataclass(frozen=True)
class InvoiceTotals:
    """Derived figures of one invoice (research R14)."""

    subtotal: Decimal
    discount_total: Decimal
    reissue_total: Decimal
    refund_reversal_total: Decimal
    vat_amount: Decimal
    total: Decimal
    allocated: Decimal
    moved_to_credit: Decimal
    amount_settled: Decimal
    balance_due: Decimal
    status: str
    is_overdue: bool
    profit: Decimal


def invoice_totals(invoice: Any, today: dt.date | None = None) -> InvoiceTotals:
    """All derived figures for one invoice."""
    lines = list(invoice.lines.all())
    amounts = [line_amounts(line) for line in lines]
    subtotal = sum((Decimal(line.quantity) * line.unit_price for line in lines), ZERO)
    discount_total = sum((line.discount for line in lines), ZERO)
    reissue_total = sum((a.reissue_charges for a in amounts), ZERO)
    refund_total = sum((a.revenue_reversed for a in amounts), ZERO)
    vat = (
        sum((line.vat_amount for line in lines), ZERO)
        + sum((a.reissue_vat for a in amounts), ZERO)
        - sum((a.vat_reversed for a in amounts), ZERO)
    )
    total = subtotal - discount_total + reissue_total - refund_total + vat
    allocated = sum((a.amount for a in invoice.allocations.all()), ZERO) if invoice.pk else ZERO
    moved = sum(
        (a.approved_refund.customer_refund_amount for a in amounts if a.approved_refund), ZERO
    )
    settled = allocated - moved
    balance = max(total - settled, ZERO)
    today = today or timezone.localdate()
    if invoice.state == InvoiceState.DRAFT:
        status = InvoiceStatus.DRAFT
    elif invoice.state == InvoiceState.CANCELLED:
        status = InvoiceStatus.CANCELLED
        balance = ZERO
    elif lines and all(a.status == LineStatus.REFUNDED for a in amounts) and balance == ZERO:
        status = InvoiceStatus.REFUNDED
    elif balance == ZERO:
        status = InvoiceStatus.PAID
    elif settled > ZERO:
        status = InvoiceStatus.PARTIALLY_PAID
    else:
        status = InvoiceStatus.UNPAID
    overdue = (
        invoice.state == InvoiceState.CONFIRMED and invoice.due_date < today and balance > ZERO
    )
    return InvoiceTotals(
        subtotal=subtotal,
        discount_total=discount_total,
        reissue_total=reissue_total,
        refund_reversal_total=refund_total,
        vat_amount=vat,
        total=total,
        allocated=allocated,
        moved_to_credit=moved,
        amount_settled=settled,
        balance_due=balance,
        status=str(status),
        is_overdue=overdue,
        profit=sum((a.profit for a in amounts), ZERO),
    )


def paid_percent(totals: Any) -> int:
    """Share of the total already settled, 0–100, for the paid progress bar."""
    if totals.total <= ZERO:
        return 0
    return min(int(totals.amount_settled * 100 / totals.total), 100)


def profit_margin(totals: Any) -> Decimal | None:
    """Profit as a percentage of revenue without VAT, one decimal; None when there is none."""
    revenue = totals.total - totals.vat_amount
    if revenue <= ZERO:
        return None
    return (totals.profit * 100 / revenue).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def unapplied_amount(payment: Any) -> Decimal:
    """Part of a payment not allocated to an invoice or opening balance: kept as customer credit."""
    applied = sum((a.amount for a in payment.allocations.all()), ZERO)
    return max(payment.amount - applied, ZERO)


def paid_for_line(invoice: Any, target_line: Any) -> Decimal:
    """Payments allocated to the invoice, apportioned to lines oldest-first (by position) — R15."""
    totals = invoice_totals(invoice)
    remaining = totals.allocated - totals.moved_to_credit
    for line in invoice.lines.all():
        a = line_amounts(line)
        if a.approved_refund is not None and line.pk != target_line.pk:
            # A refunded line keeps only its refund charge as revenue.
            due = a.approved_refund.refund_charge
        else:
            due = a.current_gross
        share = min(max(remaining, ZERO), due)
        if line.pk == target_line.pk:
            return share
        remaining -= share
    return ZERO  # pragma: no cover - the target line always belongs to the invoice
