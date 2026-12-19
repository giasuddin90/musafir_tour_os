"""Vendor services (contracts/services.md vendors.services; research R17).

The vendor ledger is not a table: it is the date-ordered union of the rows that caused it, so the balance
always equals the sum of its entries (SC-012). Sales rows come through `sales.services`.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.core.paginator import Page, Paginator
from django.db import transaction
from django.db.models import Count, Sum
from django.urls import reverse
from django.utils import timezone

from company.services import get_settings
from core.constants import DocType, NotificationKind
from core.exceptions import DomainError
from core.models import Notification
from core.money import ZERO, to_money
from core.services import next_document_number, notify
from vendors.models import Vendor, VendorOpeningBalance, VendorPayment, VendorPaymentAllocation


@dataclass(frozen=True)
class VendorBalance:
    """What Musafir owes the vendor (sum of ledger rows), refunds still pending from it and
    everything paid to it so far."""

    owed: Decimal
    pending_refunds: Decimal
    paid: Decimal


@dataclass
class DueRow:
    """One unpaid vendor cost (after payments applied oldest-first for display)."""

    vendor: Any
    line: Any
    due_date: dt.date
    amount: Decimal
    remaining: Decimal
    days_late: int = 0


@transaction.atomic
def create_vendor(
    data: dict[str, Any], opening_balance: dict[str, Any] | None = None, by_user: Any = None
) -> Vendor:
    """Create a vendor with an optional opening balance (FR-032a)."""
    vendor = Vendor.objects.create(**data)
    if opening_balance and opening_balance.get("amount"):
        VendorOpeningBalance.objects.create(
            vendor=vendor,
            direction=opening_balance["direction"],
            amount=to_money(opening_balance["amount"]),
            as_of_date=opening_balance["as_of_date"],
            note=opening_balance.get("note", ""),
            created_by=by_user,
        )
    return vendor


def can_delete_vendor(vendor: Vendor) -> bool:
    """Only a vendor with no history (no invoice lines, payments or opening balance) can go.

    The rest are money records: invoice costs, payments and dues would point at a vendor that is
    gone, so they are turned off (`is_active`) instead.
    """
    from sales.services import vendor_has_lines

    return not (
        VendorOpeningBalance.objects.filter(vendor=vendor).exists()
        or VendorPayment.objects.filter(vendor=vendor).exists()
        or vendor_has_lines(vendor)
    )


@transaction.atomic
def delete_vendor(vendor: Vendor, by_user: Any) -> None:
    """Soft-delete a vendor added by mistake; it stops being any service's default vendor."""
    from sales.services import clear_default_vendor

    vendor = Vendor.objects.select_for_update().get(pk=vendor.pk)
    if not can_delete_vendor(vendor):
        raise DomainError(
            "VENDOR_HAS_HISTORY",
            "This vendor has invoices or payments, so it can't be deleted. "
            "To stop using it, turn off Active instead.",
        )
    clear_default_vendor(vendor)
    vendor.soft_delete(by_user)


def vendor_ledger_rows(vendor: Vendor) -> list[Any]:
    """All research-R17 rows, date-ordered, with a running balance (positive = Musafir owes)."""
    from sales.services import LedgerRow, vendor_source_rows

    rows: list[Any] = []
    opening = VendorOpeningBalance.objects.filter(vendor=vendor).first()
    if opening is not None:
        sign = 1 if opening.direction == "MUSAFIR_OWES" else -1
        rows.append(
            LedgerRow(
                opening.as_of_date, "OPENING", "Opening balance", sign * opening.amount, order=0
            )
        )
    rows += vendor_source_rows(vendor)
    for payment in VendorPayment.objects.filter(vendor=vendor):
        rows.append(
            LedgerRow(
                payment.paid_on,
                "PAYMENT",
                f"Payment {payment.number} ({payment.get_method_display()})",
                -payment.amount,
                reverse("vendors:detail", args=[vendor.pk]) + f"#payment-{payment.pk}",
                order=6,
            )
        )
    rows.sort(key=lambda r: (r.date, r.order))
    running = ZERO
    for row in rows:
        running += row.amount
        row.running = running
    return rows


def vendor_ledger(vendor: Vendor, page: Any = 1, per_page: int = 10) -> Page:
    """Paginated vendor ledger, ten rows a page so the card stays short."""
    return Paginator(vendor_ledger_rows(vendor), per_page).get_page(page)


def vendor_balance(vendor: Vendor) -> VendorBalance:
    """Balance owed (sum of ledger rows), pending vendor refunds and the total paid."""
    from sales.services import pending_vendor_refunds

    owed = sum((r.amount for r in vendor_ledger_rows(vendor)), ZERO)
    pending = pending_vendor_refunds(vendor).aggregate(t=Sum("vendor_refund_amount"))["t"] or ZERO
    paid = VendorPayment.objects.filter(vendor=vendor).aggregate(t=Sum("amount"))["t"] or ZERO
    return VendorBalance(owed=owed, pending_refunds=pending, paid=paid)


def dues(
    vendor: Vendor | None = None, within_days: int | None = None, today: dt.date | None = None
) -> list[DueRow]:
    """Unpaid vendor costs, oldest due first; unallocated payments applied oldest-first for display."""
    from sales.services import vendor_cost_items

    today = today or timezone.localdate()
    vendors = (
        [vendor]
        if vendor is not None
        else list(Vendor.objects.filter(invoice_lines__isnull=False).distinct())
    )
    result: list[DueRow] = []
    for v in vendors:
        items = vendor_cost_items(v)
        allocated = {
            row["invoice_line"]: row["total"]
            for row in VendorPaymentAllocation.objects.filter(payment__vendor=v)
            .values("invoice_line")
            .annotate(total=Sum("amount"))
        }
        paid_total = VendorPayment.objects.filter(vendor=v).aggregate(t=Sum("amount"))["t"] or ZERO
        free = paid_total - sum(allocated.values(), ZERO)
        opening = VendorOpeningBalance.objects.filter(vendor=v, direction="VENDOR_OWES").first()
        if opening is not None:
            free += opening.amount
        opening_owed = VendorOpeningBalance.objects.filter(
            vendor=v, direction="MUSAFIR_OWES"
        ).first()
        if opening_owed is not None:
            take = min(free, opening_owed.amount)
            free -= take
        for item in items:
            remaining = item["amount"] - allocated.get(item["line"].pk, ZERO)
            if remaining <= 0:
                continue
            take = min(free, remaining)
            free -= take
            remaining -= take
            if remaining <= 0:
                continue
            if within_days is not None and item["due_date"] > today + dt.timedelta(
                days=within_days
            ):
                continue
            result.append(
                DueRow(
                    vendor=v,
                    line=item["line"],
                    due_date=item["due_date"],
                    amount=item["amount"],
                    remaining=remaining,
                    days_late=max((today - item["due_date"]).days, 0),
                )
            )
    result.sort(key=lambda r: (r.due_date, r.vendor.name))
    return result


@dataclass(frozen=True)
class DuesSummary:
    """Totals over a list of dues for the vendor page header (calculated, never stored)."""

    count: int
    unpaid_total: Decimal
    overdue_count: int
    overdue_total: Decimal
    upcoming_count: int
    upcoming_total: Decimal
    due_soon_total: Decimal
    soon_until: dt.date
    next_due: DueRow | None


def dues_summary(rows: list[DueRow], today: dt.date, soon_days: int = 7) -> DuesSummary:
    """Split dues into overdue (before today) and due soon (today .. today + `soon_days`)."""
    overdue = [r for r in rows if r.due_date < today]
    upcoming = [r for r in rows if r.due_date >= today]
    soon_until = today + dt.timedelta(days=soon_days)
    return DuesSummary(
        count=len(rows),
        unpaid_total=sum((r.remaining for r in rows), ZERO),
        overdue_count=len(overdue),
        overdue_total=sum((r.remaining for r in overdue), ZERO),
        upcoming_count=len(upcoming),
        upcoming_total=sum((r.remaining for r in upcoming), ZERO),
        due_soon_total=sum((r.remaining for r in upcoming if r.due_date <= soon_until), ZERO),
        soon_until=soon_until,
        next_due=min(upcoming, key=lambda r: r.due_date, default=None),
    )


def filter_dues(rows: list[DueRow], show: str, today: dt.date) -> list[DueRow]:
    """Rows behind a dues summary card: `upcoming` (due today or later), `overdue`, `soon` (same
    window as the card) or anything else (every unpaid cost)."""
    if show == "upcoming":
        return [r for r in rows if r.due_date >= today]
    if show == "overdue":
        return [r for r in rows if r.due_date < today]
    if show == "soon":
        until = dues_summary([], today).soon_until
        return [r for r in rows if today <= r.due_date <= until]
    return rows


def owed_by_vendor(rows: list[DueRow]) -> list[tuple[str, Decimal]]:
    """(vendor name, still unpaid) for each vendor in `rows`, for the dues page pie."""
    owed: dict[Any, list[Any]] = {}
    for row in rows:
        owed.setdefault(row.vendor.pk, [row.vendor.name, ZERO])[1] += row.remaining
    return [(name, total) for name, total in owed.values()]


@dataclass(frozen=True)
class DuesOverview:
    """All vendors' dues at a glance: totals, per-vendor summaries and refunds still to come back."""

    rows: list[DueRow]
    summary: DuesSummary
    by_vendor: dict[Any, DuesSummary]
    pending_refunds: Decimal
    pending_count: int


def dues_overview(today: dt.date) -> DuesOverview:
    """Summary strip for the vendor directory and the dues page (calculated, never stored)."""
    from sales.services import pending_vendor_refunds

    rows = dues(today=today)
    grouped: dict[Any, list[DueRow]] = {}
    for row in rows:
        grouped.setdefault(row.vendor.pk, []).append(row)
    pending = pending_vendor_refunds().aggregate(t=Sum("vendor_refund_amount"), n=Count("pk"))
    return DuesOverview(
        rows=rows,
        summary=dues_summary(rows, today),
        by_vendor={pk: dues_summary(group, today) for pk, group in grouped.items()},
        pending_refunds=pending["t"] or ZERO,
        pending_count=pending["n"],
    )


@transaction.atomic
def record_vendor_payment(
    vendor: Vendor, data: dict[str, Any], allocations: list[dict[str, Any]], by_user: Any
) -> VendorPayment:
    """Record money paid to a vendor; optional allocations to its invoice lines (FR-032b)."""
    from finance.services import money_account_for
    from sales.services import as_date, line_for_vendor_allocation, vendor_cost_items

    amount = to_money(data.get("amount"))
    if amount <= 0:
        raise DomainError("AMOUNT_INVALID", "The amount must be more than zero.")
    method = data.get("method") or "CASH"
    account = money_account_for(
        data.get("paying_account_id") or getattr(data.get("paying_account"), "pk", None),
        method,
    )
    reference = (data.get("reference") or "").strip()
    if method != "CASH" and not reference:
        raise DomainError("REFERENCE_REQUIRED", "Enter the transfer or transaction reference.")
    total_alloc = sum((to_money(a["amount"]) for a in allocations), ZERO)
    if total_alloc > amount:
        raise DomainError("ALLOCATION_TOO_HIGH", "Allocations are more than the payment.")
    paid_on = as_date(data.get("paid_on")) or timezone.localdate()
    payment = VendorPayment.objects.create(
        number=next_document_number(DocType.VENDOR_PAYMENT, paid_on),
        vendor=vendor,
        amount=amount,
        paid_on=paid_on,
        method=method,
        paying_account=account,
        reference=reference,
        paid_by=by_user,
        note=data.get("note", "") or "",
    )
    owed = {item["line"].pk: item["amount"] for item in vendor_cost_items(vendor)}
    for item in allocations:
        value = to_money(item["amount"])
        if value <= 0:
            continue
        line = line_for_vendor_allocation(getattr(item["line"], "pk", item["line"]), vendor)
        already = (
            VendorPaymentAllocation.objects.filter(invoice_line=line).aggregate(t=Sum("amount"))[
                "t"
            ]
            or ZERO
        )
        if value > owed.get(line.pk, ZERO) - already:
            raise DomainError(
                "ALLOCATION_TOO_HIGH", "That is more than the unpaid cost of the line."
            )
        VendorPaymentAllocation.objects.create(payment=payment, invoice_line=line, amount=value)
    return payment


@transaction.atomic
def settle_vendor_refund(refund: Any, mode: str, data: dict[str, Any], by_user: Any) -> Any:
    """Mark a pending vendor refund RECEIVED (money into an account) or ADJUSTED (against the balance)."""
    from finance.services import money_account_for
    from sales.services import as_date, get_refund_for_settlement

    if not by_user.has_perm("vendors.settle_vendor_refund"):
        raise DomainError("FORBIDDEN", "You cannot settle vendor refunds.", 403)
    refund = get_refund_for_settlement(refund.pk)
    settled_on = as_date(data.get("settled_on")) or timezone.localdate()
    if mode == "RECEIVED":
        method = data.get("method") or "BANK_TRANSFER"
        account = money_account_for(
            data.get("account_id") or getattr(data.get("account"), "pk", None), method
        )
        refund.vendor_refund_method = method
        refund.vendor_refund_account = account
        refund.vendor_refund_reference = data.get("reference", "") or ""
        refund.vendor_refund_status = "RECEIVED"
    elif mode == "ADJUSTED":
        refund.vendor_refund_status = "ADJUSTED"
    else:
        raise DomainError("INVALID_MODE", "Choose received or adjusted.")
    refund.vendor_refund_settled_on = settled_on
    refund.save()
    return refund


def alert_vendor_dues(today: dt.date | None = None) -> int:
    """Alert vendor managers and accounts once per due line within `vendor_due_alert_days` (FR-033)."""
    from users.services import active_users_with_perm

    today = today or timezone.localdate()
    days = get_settings().vendor_due_alert_days
    users = active_users_with_perm("vendors.add_vendorpayment")
    count = 0
    for row in dues(within_days=days, today=today):
        key = f"vendor-due:{row.line.pk}:{row.due_date}"
        if Notification.objects.filter(dedupe_key=key).exists():
            continue
        from core.money import format_bdt

        text = f"{row.vendor} due {row.due_date:%d %b}: {format_bdt(row.remaining)} ({row.line.invoice.number})"
        for user in users:
            count += int(
                notify(user, NotificationKind.VENDOR_DUE, text, "/vendors/dues/", key) is not None
            )
    return count
