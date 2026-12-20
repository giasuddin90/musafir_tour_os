"""Sales services (contracts/services.md sales.services; research R14–R19, R24).

Every money function runs in one `transaction.atomic()`, locks the rows it changes and writes an audit
entry. There is no journal: totals, balances and ledgers are derived from these rows.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.core.paginator import Page, Paginator
from django.db import transaction
from django.db.models import Count, Max, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy

from audit.constants import AuditAction
from audit.services import record
from company.services import get_settings
from core.constants import DocType, NotificationKind, ServiceType
from core.exceptions import DomainError
from core.money import ZERO, percent_of, to_money
from core.services import next_document_number, notify, notify_many
from sales.amounts import invoice_totals, line_amounts, paid_for_line
from sales.constants import (
    REFERENCE_REQUIRED,
    CustomerPaymentMethod,
    CustomerSettlement,
    InvoiceState,
    LineStatus,
    RefundStatus,
    VendorRefundStatus,
)
from sales.models import (
    CustomerRefundPayout,
    Instalment,
    Invoice,
    InvoiceLine,
    LineRefund,
    LineReissue,
    Payment,
    PaymentAllocation,
    ServiceItem,
)

SHARE_KINDS: dict[str, Any] = {"i": Invoice, "r": Payment, "n": CustomerRefundPayout}

# --------------------------------------------------------------------------- helpers


def as_date(value: Any) -> dt.date | None:
    """Accept a date or an ISO string."""
    if value in (None, ""):
        return None
    if isinstance(value, dt.date):
        return value
    from django.utils.dateparse import parse_date

    parsed = parse_date(str(value))
    if parsed is None:
        raise DomainError("VALIDATION_ERROR", f"Not a date: {value}")
    return parsed


def discount_percent(quantity: int, unit_price: Decimal, discount: Decimal) -> Decimal:
    """Discount as a percentage of the line price."""
    gross = Decimal(quantity) * unit_price
    return Decimal("0") if gross <= 0 else (discount / gross * 100)


def check_discount(by_user: Any, quantity: int, unit_price: Decimal, discount: Decimal) -> None:
    """Refuse discounts above the role limit unless the user may approve them (FR-036)."""
    if discount <= 0 or by_user.has_perm("sales.approve_discount") or by_user.is_superuser:
        return
    limit = (
        Decimal(str(by_user.role.discount_limit_percent))
        if getattr(by_user, "role", None)
        else Decimal("0")
    )
    if discount_percent(quantity, unit_price, discount) > limit:
        raise DomainError(
            "DISCOUNT_OVER_LIMIT",
            f"Discounts above {limit}% need approval by a user who may approve discounts.",
            403,
        )


def can_see_cost(user: Any) -> bool:
    """`sales.view_cost_price` (vendor, cost, profit)."""
    return bool(user.has_perm("sales.view_cost_price"))


def _vendor_due_date(line: InvoiceLine, issue_date: dt.date) -> dt.date | None:
    """When the vendor must be paid: the earlier of its payment terms and the travel date.

    A ticket issued now for a flight months away is due on the vendor's terms; a hotel stay
    that starts before the terms run out is due by check-in. With no terms, the travel date
    (or, without one, the invoice date).
    """
    if line.vendor_id is None:
        return None
    days = line.vendor.default_payment_days if line.vendor else None
    by_terms = issue_date + dt.timedelta(days=days) if days else None
    if by_terms and line.travel_date:
        return min(by_terms, line.travel_date)
    return by_terms or line.travel_date or issue_date


# --------------------------------------------------------------------------- pricing and drafts


@dataclass
class PricedLine:
    """One priced line (no writes)."""

    line_total: Decimal
    vat_amount: Decimal
    profit: Decimal | None


@dataclass
class PricedInvoice:
    """`price_invoice()` result (contracts/ajax.md invoice-price)."""

    subtotal: Decimal
    discount_total: Decimal
    vat_applies: bool
    vat_rate: Decimal | None
    vat_amount: Decimal
    total: Decimal
    customer_credit_available: Decimal
    lines: list[PricedLine] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)


def price_invoice(customer: Any, lines: list[dict[str, Any]], by_user: Any) -> PricedInvoice:
    """Price an unsaved invoice with the current VAT setting; applies the discount limit."""
    company = get_settings()
    rate = company.vat_rate if company.vat_enabled else None
    priced = PricedInvoice(
        ZERO,
        ZERO,
        bool(rate is not None),
        rate,
        ZERO,
        ZERO,
        customer_credit(customer) if customer else ZERO,
    )
    from customers.services import customers_with_passport_expiring

    soon = (
        set(
            customers_with_passport_expiring(company.passport_warning_months).values_list(
                "pk", flat=True
            )
        )
        if customer
        else set()
    )
    for index, raw in enumerate(lines):
        quantity = int(raw.get("quantity") or 1)
        unit_price = to_money(raw.get("unit_price"))
        discount = to_money(raw.get("discount"))
        if quantity < 1 or unit_price < 0 or discount < 0 or discount > quantity * unit_price:
            raise DomainError(
                "VALIDATION_ERROR", f"Line {index + 1}: check quantity, price and discount."
            )
        check_discount(by_user, quantity, unit_price, discount)
        line_total = Decimal(quantity) * unit_price - discount
        vat = percent_of(line_total, rate) if rate is not None else ZERO
        cost = raw.get("vendor_cost")
        profit = None if cost in (None, "") else line_total - to_money(cost)
        priced.subtotal += Decimal(quantity) * unit_price
        priced.discount_total += discount
        priced.vat_amount += vat
        priced.lines.append(PricedLine(line_total, vat, profit))
        for traveller_id in raw.get("traveller_ids") or []:
            if int(traveller_id) in soon:
                priced.warnings.append({"line": index, "code": "PASSPORT_EXPIRES_SOON"})
    priced.total = priced.subtotal - priced.discount_total + priced.vat_amount
    return priced


def _write_lines(invoice: Invoice, lines: list[dict[str, Any]], by_user: Any) -> None:
    from sales.line_details import describe_errors, validate_details

    cost_ok = can_see_cost(by_user)
    old = {line.pk: line for line in invoice.lines.all()}
    invoice.lines.all().delete()
    for position, raw in enumerate(lines):
        quantity = int(raw.get("quantity") or 1)
        unit_price = to_money(raw.get("unit_price"))
        discount = to_money(raw.get("discount"))
        check_discount(by_user, quantity, unit_price, discount)
        service_type = raw.get("service_type") or (
            raw["service_item"].service_type if raw.get("service_item") else "OTHER"
        )
        details, pnr, ticket, errors = validate_details(
            service_type, raw.get("details_raw") or raw.get("details") or {}
        )
        if errors:
            raise DomainError(
                "VALIDATION_ERROR",
                describe_errors(position, errors),
            )
        previous = old.get(int(raw["id"])) if raw.get("id") else None
        vendor = raw.get("vendor")
        cost = raw.get("vendor_cost") if cost_ok else (previous.vendor_cost if previous else None)
        line = InvoiceLine.objects.create(
            invoice=invoice,
            position=position,
            service_item=raw.get("service_item"),
            service_type=service_type,
            description=raw.get("description")
            or (raw["service_item"].name if raw.get("service_item") else service_type),
            pnr=pnr,
            ticket_no=ticket,
            details=details,
            travel_date=raw.get("travel_date"),
            quantity=quantity,
            unit_price=unit_price,
            discount=discount,
            vendor=vendor,
            vendor_cost=to_money(cost) if cost not in (None, "") and vendor is not None else None,
            vendor_reference=raw.get("vendor_reference", "") or "",
            vendor_cost_due_date=raw.get("vendor_cost_due_date"),
        )
        travellers = raw.get("travellers") or []
        if travellers:
            valid = invoice.customer.travellers.filter(
                pk__in=[getattr(t, "pk", t) for t in travellers]
            )
            line.travellers.set(valid)


@transaction.atomic
def save_draft(data: dict[str, Any], by_user: Any, invoice: Invoice | None = None) -> Invoice:
    """Create or replace a DRAFT invoice with its lines and instalments."""
    customer = data["customer"]
    if not data.get("lines"):
        raise DomainError("NO_LINES", "Add at least one service.")
    if invoice is None:
        invoice = Invoice(customer=customer, owner=by_user)
    elif invoice.state != InvoiceState.DRAFT:
        raise DomainError("NOT_DRAFT", "Only drafts can be edited.", 409)
    issue = as_date(data.get("issue_date")) or timezone.localdate()
    invoice.customer = customer
    invoice.lead = data.get("lead")
    invoice.issue_date = issue
    invoice.due_date = as_date(data.get("due_date")) or issue
    if invoice.due_date < invoice.issue_date:
        raise DomainError("VALIDATION_ERROR", "The due date cannot be before the invoice date.")
    invoice.notes = data.get("notes", "")
    invoice.save()
    _write_lines(invoice, data["lines"], by_user)
    invoice.instalments.all().delete()
    for item in data.get("instalments") or []:
        if item.get("amount"):
            Instalment.objects.create(
                invoice=invoice, due_date=item["due_date"], amount=to_money(item["amount"])
            )
    return invoice


@transaction.atomic
def delete_draft(invoice: Invoice, by_user: Any) -> None:
    """Soft-delete a draft (confirmed invoices are never deleted)."""
    if invoice.state != InvoiceState.DRAFT:
        raise DomainError("NOT_DRAFT", "Confirmed invoices cannot be deleted.", 409)
    invoice.soft_delete(by_user)


def _notify_cost_missing(invoice: Invoice) -> None:
    missing = [line for line in invoice.lines.all() if line.vendor_cost_missing]
    if not missing:
        return
    from users.services import active_users_with_perm

    users = active_users_with_perm("sales.change_invoiceline")
    text = f"Vendor cost missing on {invoice.number} ({len(missing)} line{'s' if len(missing) > 1 else ''})"
    notify_many(
        users,
        NotificationKind.VENDOR_COST_MISSING,
        text,
        f"/invoices/{invoice.pk}/",
        f"cost-missing:{invoice.pk}",
    )


@transaction.atomic
def confirm_invoice(
    invoice: Invoice,
    by_user: Any,
    *,
    send_via: list[str] | None = None,
    payment: dict[str, Any] | None = None,
) -> tuple[Invoice, Payment | None]:
    """Number, VAT snapshot, lead → WON, optional payment and share — one transaction (FR-039a)."""
    invoice = Invoice.objects.select_for_update(of=("self",)).get(pk=invoice.pk)
    if invoice.state != InvoiceState.DRAFT:
        raise DomainError("NOT_DRAFT", "This invoice is already confirmed.", 409)
    lines = list(invoice.lines.select_related("vendor"))
    if not lines:
        raise DomainError("NO_LINES", "Add at least one service.")
    if send_via and not invoice.customer.has_contact:
        raise DomainError(
            "CUSTOMER_CONTACT_MISSING", "Add the customer's phone or email before sending."
        )
    company = get_settings()
    invoice.vat_applies = bool(company.vat_enabled)
    invoice.vat_rate_snapshot = company.vat_rate if company.vat_enabled else None
    for line in lines:
        line_total = Decimal(line.quantity) * line.unit_price - line.discount
        line.vat_amount = percent_of(line_total, company.vat_rate) if company.vat_enabled else ZERO
        if line.vendor_id and line.vendor_cost_due_date is None:
            line.vendor_cost_due_date = _vendor_due_date(line, invoice.issue_date)
        line.save(update_fields=["vat_amount", "vendor_cost_due_date", "updated_at"])
    invoice.number = next_document_number(DocType.INVOICE, invoice.issue_date)
    invoice.state = InvoiceState.CONFIRMED
    invoice.confirmed_at = timezone.now()
    invoice.confirmed_by = by_user
    setattr(invoice, "_audit_action", AuditAction.CONFIRM)
    invoice.save()
    instalments = list(invoice.instalments.all())
    if instalments:
        total = invoice_totals(invoice).total
        if sum((i.amount for i in instalments), ZERO) != total:
            raise DomainError(
                "INSTALMENTS_MISMATCH", "Instalments must add up to the invoice total."
            )
    if invoice.lead_id:
        from crm.services import on_invoice_confirmed

        on_invoice_confirmed(invoice.lead_id)
    _notify_cost_missing(invoice)
    from operations.services import open_cases_for_invoice

    open_cases_for_invoice(invoice, by_user)  # every confirmed booking gets an operations case
    received = None
    if payment:
        amount = to_money(payment.get("amount"))
        received = record_payment(
            invoice.customer,
            payment,
            [{"invoice": invoice, "amount": min(amount, invoice_totals(invoice).balance_due)}],
            by_user,
        )
    if send_via:
        transaction.on_commit(lambda: share_document(invoice, send_via, by_user))
    return invoice, received


@transaction.atomic
def set_vendor_cost(
    line: InvoiceLine,
    vendor: Any,
    cost: Any,
    reference: str,
    due_date: dt.date | None,
    by_user: Any,
) -> InvoiceLine:
    """Fill in or correct a line's vendor and cost (audited; ledgers and P&L read the new value)."""
    if not can_see_cost(by_user):
        raise DomainError("FORBIDDEN", "You cannot see vendor costs.", 403)
    line = (
        InvoiceLine.objects.select_for_update(of=("self",))
        .select_related("invoice")
        .get(pk=line.pk)
    )
    if line.invoice.state == InvoiceState.CANCELLED:
        raise DomainError("CANCELLED", "The invoice is cancelled.", 409)
    if (
        line.vendor_cost is not None
        and line.invoice.state == InvoiceState.CONFIRMED
        and not (
            by_user.has_perm("vendors.change_vendor")
            or by_user.has_perm("sales.change_invoiceline")
        )
    ):
        raise DomainError("FORBIDDEN", "Only the vendor manager can correct a vendor cost.", 403)
    if vendor is None:
        raise DomainError("VENDOR_REQUIRED", "Choose the vendor.")
    line.vendor = vendor
    line.vendor_cost = to_money(cost)
    line.vendor_reference = reference or ""
    line.vendor_cost_due_date = (
        due_date or line.vendor_cost_due_date or _vendor_due_date(line, line.invoice.issue_date)
    )
    line.save()
    if not line.invoice.lines.filter(vendor__isnull=False, vendor_cost__isnull=True).exists():
        from core.models import Notification

        Notification.objects.filter(
            dedupe_key=f"cost-missing:{line.invoice_id}", is_read=False
        ).update(is_read=True)
    return line


# --------------------------------------------------------------------------- payments


def possible_duplicate_payments(
    method: str, reference: str, exclude: Any = None
) -> list[dict[str, Any]]:
    """Customer and vendor payments with the same method + reference (warning only)."""
    reference = (reference or "").strip()
    if not reference:
        return []
    rows = []
    for p in Payment.objects.filter(method=method, reference__iexact=reference).exclude(
        pk=getattr(exclude, "pk", None)
    ):
        rows.append(
            {"number": p.number, "amount": p.amount, "date": p.received_on, "kind": "customer"}
        )
    try:
        from vendors.models import VendorPayment
    except ImportError:  # pragma: no cover
        return rows
    for vp in VendorPayment.objects.filter(method=method, reference__iexact=reference):
        rows.append(
            {"number": vp.number, "amount": vp.amount, "date": vp.paid_on, "kind": "vendor"}
        )
    return rows


def opening_outstanding(opening: Any) -> Decimal:
    """What is still collectable on a CUSTOMER_OWES opening balance."""
    paid = sum((a.amount for a in opening.allocations.all()), ZERO)
    return max(opening.amount - paid, ZERO)


@transaction.atomic
def record_payment(
    customer: Any, data: dict[str, Any], allocations: list[dict[str, Any]], by_user: Any
) -> Payment:
    """Money received (or customer credit used); allocate to invoices / opening balance; excess → credit."""
    from finance.services import money_account_for

    amount = to_money(data.get("amount"))
    method = data.get("method") or CustomerPaymentMethod.CASH
    if amount <= 0:
        raise DomainError("AMOUNT_INVALID", "The amount must be more than zero.")
    account = None
    reference = (data.get("reference") or "").strip()
    if method == CustomerPaymentMethod.CUSTOMER_CREDIT:
        if amount > customer_credit(customer):
            raise DomainError("CREDIT_TOO_LOW", "The customer does not have that much credit.")
    else:
        account = money_account_for(
            data.get("receiving_account_id") or getattr(data.get("receiving_account"), "pk", None),
            method,
        )
        if method in REFERENCE_REQUIRED and not reference:
            raise DomainError(
                "REFERENCE_REQUIRED", "Enter the transaction ID, cheque or slip number."
            )
    allocated = sum((to_money(a["amount"]) for a in allocations if to_money(a["amount"]) > 0), ZERO)
    if allocated > amount:
        raise DomainError("ALLOCATION_TOO_HIGH", "Allocations are more than the payment.")
    if method == CustomerPaymentMethod.CUSTOMER_CREDIT and allocated != amount:
        raise DomainError(
            "ALLOCATION_REQUIRED", "Customer credit must be applied to invoices in full."
        )
    received_on = as_date(data.get("received_on")) or timezone.localdate()
    payment = Payment.objects.create(
        number=next_document_number(DocType.RECEIPT, received_on),
        customer=customer,
        amount=amount,
        received_on=received_on,
        method=method,
        receiving_account=account,
        reference=reference,
        received_by=by_user,
    )
    for item in allocations:
        value = to_money(item["amount"])
        if value <= 0:
            continue
        if item.get("invoice") is not None:
            invoice = Invoice.objects.select_for_update(of=("self",)).get(pk=item["invoice"].pk)
            if invoice.customer_id != customer.pk or invoice.state != InvoiceState.CONFIRMED:
                raise DomainError(
                    "ALLOCATION_INVALID",
                    "Payments can only be applied to this customer's confirmed invoices.",
                )
            if value > invoice_totals(invoice).balance_due:
                raise DomainError(
                    "ALLOCATION_TOO_HIGH", f"{invoice.number} has less than that due."
                )
            PaymentAllocation.objects.create(payment=payment, invoice=invoice, amount=value)
        else:
            from customers.models import CustomerOpeningBalance

            opening = CustomerOpeningBalance.objects.select_for_update(of=("self",)).get(
                pk=item["opening_balance"].pk
            )
            if (
                opening.customer_id != customer.pk
                or opening.direction != "CUSTOMER_OWES"
                or value > opening_outstanding(opening)
            ):
                raise DomainError(
                    "ALLOCATION_TOO_HIGH", "That is more than the opening balance still due."
                )
            PaymentAllocation.objects.create(payment=payment, opening_balance=opening, amount=value)
    return payment


# --------------------------------------------------------------------------- customer balance, credit, ledger


@dataclass
class LedgerRow:
    """One customer- or vendor-ledger row."""

    date: dt.date
    kind: str
    description: str
    amount: Decimal
    url: str = ""
    running: Decimal = ZERO
    order: int = 0


def customer_ledger_rows(customer: Any) -> list[LedgerRow]:
    """All research-R18 rows for the customer, date-ordered with a running balance."""
    rows: list[LedgerRow] = []
    opening = getattr(customer, "opening_balance", None) if _has_opening(customer) else None
    if opening is not None:
        sign = 1 if opening.direction == "CUSTOMER_OWES" else -1
        rows.append(
            LedgerRow(
                opening.as_of_date, "OPENING", "Opening balance", sign * opening.amount, order=0
            )
        )
    invoices = (
        Invoice.objects.filter(
            customer=customer, state__in=[InvoiceState.CONFIRMED, InvoiceState.CANCELLED]
        )
        .prefetch_related("lines")
        .order_by("issue_date")
    )
    for invoice in invoices:
        at_confirm = sum(
            (
                Decimal(ln.quantity) * ln.unit_price - ln.discount + ln.vat_amount
                for ln in invoice.lines.all()
            ),
            ZERO,
        )
        url = f"/invoices/{invoice.pk}/"
        rows.append(
            LedgerRow(
                invoice.issue_date, "INVOICE", f"Invoice {invoice.number}", at_confirm, url, order=1
            )
        )
        if invoice.state == InvoiceState.CANCELLED and invoice.cancelled_at:
            rows.append(
                LedgerRow(
                    timezone.localdate(invoice.cancelled_at),
                    "CANCEL",
                    f"Cancelled {invoice.number}",
                    -at_confirm,
                    url,
                    order=4,
                )
            )
    for reissue in LineReissue.objects.filter(
        line__invoice__customer=customer, line__invoice__state=InvoiceState.CONFIRMED
    ).select_related("line__invoice"):
        rows.append(
            LedgerRow(
                reissue.reissued_on,
                "REISSUE",
                f"Reissue on {reissue.line.invoice.number}: {reissue.line.description}",
                reissue.customer_charge + reissue.vat_amount,
                f"/invoices/{reissue.line.invoice_id}/",
                order=2,
            )
        )
    for refund in LineRefund.objects.filter(
        line__invoice__customer=customer, status=RefundStatus.APPROVED
    ).select_related("line__invoice"):
        assert refund.approved_at is not None
        rows.append(
            LedgerRow(
                timezone.localdate(refund.approved_at),
                "REFUND",
                f"Refund on {refund.line.invoice.number}: {refund.line.description}",
                -(refund.revenue_reversed + refund.vat_reversed),
                f"/invoices/{refund.line.invoice_id}/",
                order=3,
            )
        )
    for payment in Payment.objects.filter(customer=customer).exclude(
        method=CustomerPaymentMethod.CUSTOMER_CREDIT
    ):
        rows.append(
            LedgerRow(
                payment.received_on,
                "PAYMENT",
                f"Payment {payment.number} ({payment.get_method_display()})",
                -payment.amount,
                f"/payments/{payment.pk}/",
                order=5,
            )
        )
    for payout in CustomerRefundPayout.objects.filter(customer=customer):
        rows.append(
            LedgerRow(
                payout.paid_on,
                "PAYOUT",
                f"Refund paid out {payout.number}",
                payout.amount,
                f"/refund-notes/{payout.pk}/print/",
                order=6,
            )
        )
    rows.sort(key=lambda r: (r.date, r.order))
    running = ZERO
    for row in rows:
        running += row.amount
        row.running = running
    return rows


def _has_opening(customer: Any) -> bool:
    from customers.models import CustomerOpeningBalance

    return CustomerOpeningBalance.objects.filter(customer=customer).exists()


def customer_ledger(customer: Any, page: Any = 1, per_page: int = 25) -> Page:
    """Paginated customer ledger (FR-026)."""
    return Paginator(customer_ledger_rows(customer), per_page).get_page(page)


def customer_balance(customer: Any) -> Decimal:
    """Sum of the customer-ledger rows (positive = the customer owes Musafir)."""
    return sum((row.amount for row in customer_ledger_rows(customer)), ZERO)


def customer_balances(customers: Any) -> dict[Any, Decimal]:
    """`customer_balance()` for a page of customers, in a fixed number of grouped queries.

    The customer list shows one balance per row; building every row's ledger would cost
    several queries per customer. Each sum below mirrors one kind of `customer_ledger_rows()`
    entry, and the tests pin the result to `customer_balance()`.
    """
    from django.db.models import ExpressionWrapper, F, Sum

    from customers.constants import BalanceDirection
    from customers.models import CustomerOpeningBalance
    from sales.querysets import DEC

    ids = [c.pk for c in customers]
    balances: dict[Any, Decimal] = {pk: ZERO for pk in ids}

    def add(qs: Any, key: str, expr: Any, sign: int) -> None:
        rows = qs.order_by().values(key).annotate(total=Sum(expr, output_field=DEC))
        for row in rows:
            balances[row[key]] += sign * row["total"]

    if not ids:
        return balances
    openings = CustomerOpeningBalance.objects.filter(customer_id__in=ids)
    add(openings.filter(direction=BalanceDirection.CUSTOMER_OWES), "customer_id", "amount", 1)
    add(openings.filter(direction=BalanceDirection.MUSAFIR_OWES), "customer_id", "amount", -1)
    # A cancellation row reverses its invoice row, so only invoices still standing count.
    standing = Invoice.objects.filter(customer_id__in=ids).filter(
        Q(state=InvoiceState.CONFIRMED) | Q(state=InvoiceState.CANCELLED, cancelled_at__isnull=True)
    )
    at_confirm = ExpressionWrapper(
        F("quantity") * F("unit_price") - F("discount") + F("vat_amount"), output_field=DEC
    )
    add(InvoiceLine.objects.filter(invoice__in=standing), "invoice__customer_id", at_confirm, 1)
    of_customers = {"line__invoice__customer_id__in": ids}
    add(
        LineReissue.objects.filter(**of_customers, line__invoice__state=InvoiceState.CONFIRMED),
        "line__invoice__customer_id",
        F("customer_charge") + F("vat_amount"),
        1,
    )
    add(
        LineRefund.objects.filter(**of_customers, status=RefundStatus.APPROVED),
        "line__invoice__customer_id",
        F("revenue_reversed") + F("vat_reversed"),
        -1,
    )
    payments = Payment.objects.filter(customer_id__in=ids).exclude(
        method=CustomerPaymentMethod.CUSTOMER_CREDIT
    )
    add(payments, "customer_id", "amount", -1)
    add(CustomerRefundPayout.objects.filter(customer_id__in=ids), "customer_id", "amount", 1)
    return balances


def customer_invoice_summary(customer: Any) -> dict[str, Any]:
    """Outstanding and overdue figures for one customer's invoices (the profile's balance tile)."""
    from sales.querysets import invoice_summary

    qs = Invoice.objects.with_totals().filter(customer=customer)
    return invoice_summary(qs, timezone.localdate())


def ledger_totals(rows: list[LedgerRow]) -> dict[str, Decimal]:
    """Totals for the ledger page: what raised the balance, what lowered it, and the balance."""
    charged = sum((row.amount for row in rows if row.amount > 0), ZERO)
    credited = sum((-row.amount for row in rows if row.amount < 0), ZERO)
    return {"charged": charged, "credited": credited, "balance": charged - credited}


def customer_credit(customer: Any) -> Decimal:
    """Unallocated payments + approved refunds owed + opening owed to the customer − credit used − payouts."""
    from django.db.models import Sum

    def total(qs: Any, field_name: str) -> Decimal:
        return qs.aggregate(t=Sum(field_name))["t"] or ZERO

    cash = Payment.objects.filter(customer=customer).exclude(
        method=CustomerPaymentMethod.CUSTOMER_CREDIT
    )
    unallocated = total(cash, "amount") - total(
        PaymentAllocation.objects.filter(payment__in=cash), "amount"
    )
    refunds = total(
        LineRefund.objects.filter(line__invoice__customer=customer, status=RefundStatus.APPROVED),
        "customer_refund_amount",
    )
    opening = ZERO
    from customers.models import CustomerOpeningBalance

    ob = CustomerOpeningBalance.objects.filter(customer=customer, direction="MUSAFIR_OWES").first()
    if ob is not None:
        opening = ob.amount
    used = total(
        Payment.objects.filter(customer=customer, method=CustomerPaymentMethod.CUSTOMER_CREDIT),
        "amount",
    )
    payouts = total(CustomerRefundPayout.objects.filter(customer=customer), "amount")
    return max(unallocated + refunds + opening - used - payouts, ZERO)


# --------------------------------------------------------------------------- reissue


@transaction.atomic
def reissue_line(line: InvoiceLine, data: dict[str, Any], by_user: Any) -> LineReissue:
    """Record a reissue: vendor cost to the vendor ledger, charge (+VAT) to the invoice (R16)."""
    from sales.line_details import describe_errors, validate_details

    line = (
        InvoiceLine.objects.select_for_update(of=("self",))
        .select_related("invoice", "vendor")
        .get(pk=line.pk)
    )
    invoice = line.invoice
    status = line_amounts(line).status
    if invoice.state != InvoiceState.CONFIRMED or status not in (
        LineStatus.CONFIRMED,
        LineStatus.REISSUED,
    ):
        raise DomainError(
            "NOT_REISSUABLE", "Only confirmed or reissued lines can be reissued.", 409
        )
    reason = (data.get("reason") or "").strip()
    if not reason:
        raise DomainError("REASON_REQUIRED", "Enter the reason for the reissue.")
    vendor_cost = to_money(data.get("vendor_cost"))
    charge = to_money(data.get("customer_charge"))
    if vendor_cost < 0 or charge < 0:
        raise DomainError("AMOUNT_INVALID", "Amounts cannot be negative.")
    if vendor_cost > 0 and line.vendor_id is None:
        raise DomainError("VENDOR_REQUIRED", "A direct service has no vendor cost.")
    old = {
        **(line.details or {}),
        "pnr": line.pnr,
        "ticket_no": line.ticket_no,
        "travel_date": line.travel_date.isoformat() if line.travel_date else None,
    }
    raw_new = {**(line.details or {}), **(data.get("new_details") or {})}
    raw_new.setdefault("pnr", line.pnr)
    raw_new.setdefault("ticket_no", line.ticket_no)
    details, pnr, ticket, errors = validate_details(line.service_type, raw_new)
    if errors:
        raise DomainError("VALIDATION_ERROR", describe_errors(None, errors))
    new_date = as_date(data.get("new_travel_date")) or line.travel_date
    vat = (
        percent_of(charge, invoice.vat_rate_snapshot)
        if invoice.vat_applies and invoice.vat_rate_snapshot
        else ZERO
    )
    reissue = LineReissue.objects.create(
        line=line,
        reissued_on=as_date(data.get("reissued_on")) or timezone.localdate(),
        old_details=old,
        new_details={
            **details,
            "pnr": pnr or line.pnr,
            "ticket_no": ticket or line.ticket_no,
            "travel_date": new_date.isoformat() if new_date else None,
        },
        new_travel_date=as_date(data.get("new_travel_date")),
        vendor_cost=vendor_cost,
        customer_charge=charge,
        vat_amount=vat,
        reason=reason,
        created_by=by_user,
    )
    line.details = details
    if pnr:
        line.pnr = pnr
    if ticket:
        line.ticket_no = ticket
    line.travel_date = new_date
    line.save(update_fields=["details", "pnr", "ticket_no", "travel_date", "updated_at"])
    if invoice.instalments.exists() and charge + vat > 0:
        Instalment.objects.create(
            invoice=invoice, due_date=reissue.reissued_on, amount=charge + vat
        )
    record(
        by_user,
        AuditAction.REISSUE,
        line,
        {"customer_charge": [None, charge], "vendor_cost": [None, vendor_cost]},
    )
    return reissue


def reissue_preview(line: InvoiceLine, vendor_cost: Any, customer_charge: Any) -> dict[str, Any]:
    """Figures after a reissue, without saving (contracts/ajax.md reissue-preview)."""
    invoice = line.invoice
    totals = invoice_totals(invoice)
    charge = to_money(customer_charge)
    cost = to_money(vendor_cost)
    vat = (
        percent_of(charge, invoice.vat_rate_snapshot)
        if invoice.vat_applies and invoice.vat_rate_snapshot
        else ZERO
    )
    total_after = totals.total + charge + vat
    balance_after = max(total_after - totals.amount_settled, ZERO)
    status_after = (
        "PAID"
        if balance_after == 0
        else ("PARTIALLY_PAID" if totals.amount_settled > 0 else "UNPAID")
    )
    result: dict[str, Any] = {
        "invoice_total_after": total_after,
        "balance_due_after": balance_after,
        "status_after": status_after,
        "vat_amount": vat,
        "line_profit_after": line_amounts(line).profit + charge - cost,
    }
    if line.vendor_id:
        try:
            from vendors.services import vendor_balance

            assert line.vendor is not None
            result["vendor_balance_after"] = vendor_balance(line.vendor).owed + cost
        except ImportError:  # pragma: no cover
            pass
    return result


# --------------------------------------------------------------------------- refunds


def _refund_figures(
    line: InvoiceLine, vendor_refund_amount: Decimal, refund_charge: Decimal
) -> dict[str, Decimal]:
    a = line_amounts(line)
    if refund_charge > a.current_gross:
        raise DomainError(
            "REFUND_CHARGE_TOO_HIGH", "The refund charge is more than the line total."
        )
    if vendor_refund_amount > a.current_vendor_cost:
        raise DomainError(
            "VENDOR_REFUND_TOO_HIGH", "The vendor refund is more than the vendor cost."
        )
    if line.vendor_id is None and vendor_refund_amount > 0:
        raise DomainError("VENDOR_REFUND_TOO_HIGH", "A direct service has no vendor refund.")
    reversed_gross = a.current_gross - refund_charge
    vat_part = line.vat_amount + a.reissue_vat
    vat_reversed = (
        to_money(reversed_gross * vat_part / a.current_gross)
        if vat_part > 0 and a.current_gross > 0
        else ZERO
    )
    paid = paid_for_line(line.invoice, line)
    return {
        "line_current_total": a.current_gross,
        "revenue_reversed": reversed_gross - vat_reversed,
        "vat_reversed": vat_reversed,
        "paid_for_line": paid,
        "customer_refund": max(paid - refund_charge, ZERO),
        "customer_still_owes": max(refund_charge - paid, ZERO),
        "vendor_penalty": a.current_vendor_cost - vendor_refund_amount,
        "line_profit_after": (a.current_total - (reversed_gross - vat_reversed))
        - (a.current_vendor_cost - vendor_refund_amount)
        - a.linked_expenses,
    }


def refund_preview(
    line: InvoiceLine, vendor_refund_amount: Any, refund_charge: Any
) -> dict[str, Any]:
    """Figures of a refund before requesting it (contracts/ajax.md refund-preview)."""
    status = line_amounts(line).status
    if status in (LineStatus.REFUND_PENDING, LineStatus.REFUNDED):
        raise DomainError("REFUND_ALREADY_OPEN", "This line already has a refund.", 409)
    figures = _refund_figures(line, to_money(vendor_refund_amount), to_money(refund_charge))
    return {**figures, "status_after": LineStatus.REFUNDED}


def refund_figures(refund: LineRefund) -> dict[str, Any]:
    """What a refund pays back: the approval snapshot, or today's estimate while it is requested.

    A request's figures are only stored when it is approved, so until then they are worked out
    from the line as it is now. If the line can no longer carry the request (its charge is more
    than the line total, say), the stored figures are shown and nothing is estimated.
    """
    snapshot = {
        "paid_for_line": refund.paid_for_line,
        "customer_refund": refund.customer_refund_amount,
        "estimate": False,
    }
    if refund.status != RefundStatus.REQUESTED:
        return snapshot
    try:
        figures = _refund_figures(refund.line, refund.vendor_refund_amount, refund.refund_charge)
    except DomainError:
        return snapshot
    return {
        "paid_for_line": figures["paid_for_line"],
        "customer_refund": figures["customer_refund"],
        "estimate": True,
    }


@transaction.atomic
def request_refund(
    lines: list[InvoiceLine], data: dict[str, Any], by_user: Any
) -> list[LineRefund]:
    """Request a refund on one line or several lines of an invoice (needs approval, FR-040b).

    `data`: reason, and per line id `{line_id: {"vendor_refund_amount", "refund_charge"}}` under "amounts",
    or single-line `vendor_refund_amount` / `refund_charge`.
    """
    reason = (data.get("reason") or "").strip()
    if not reason:
        raise DomainError("REASON_REQUIRED", "Enter the reason for the refund.")
    refunds = []
    for line in lines:
        line = (
            InvoiceLine.objects.select_for_update(of=("self",))
            .select_related("invoice")
            .get(pk=line.pk)
        )
        if line.invoice.state != InvoiceState.CONFIRMED:
            raise DomainError("NOT_REFUNDABLE", "Only confirmed invoices can be refunded.", 409)
        if line_amounts(line).status in (LineStatus.REFUND_PENDING, LineStatus.REFUNDED):
            raise DomainError("REFUND_ALREADY_OPEN", "This line already has a refund.", 409)
        per_line = (data.get("amounts") or {}).get(line.pk) or data
        vendor_amount = to_money(per_line.get("vendor_refund_amount"))
        charge = to_money(per_line.get("refund_charge"))
        _refund_figures(line, vendor_amount, charge)
        refund = LineRefund.objects.create(
            line=line,
            reason=reason,
            refund_charge=charge,
            vendor_refund_amount=vendor_amount,
            requested_by=by_user,
        )
        record(
            by_user,
            AuditAction.REFUND_REQUEST,
            refund,
            {"refund_charge": [None, charge], "vendor_refund_amount": [None, vendor_amount]},
        )
        refunds.append(refund)
    from users.services import active_users_with_perm

    approvers = [u for u in active_users_with_perm("sales.approve_refund") if u.pk != by_user.pk]
    for refund in refunds:
        notify_many(
            approvers,
            NotificationKind.REFUND_AWAITING_APPROVAL,
            f"Refund awaiting approval: {refund.line}",
            "/refunds/?status=REQUESTED",
            f"refund-approval:{refund.pk}",
        )
    return refunds


@transaction.atomic
def approve_refund(refund: LineRefund, by_user: Any) -> LineRefund:
    """Snapshot the R15 amounts; customer refund → credit; vendor refund → pending (FR-040b)."""
    from core.models import Notification

    if not by_user.has_perm("sales.approve_refund"):
        raise DomainError("FORBIDDEN", "You cannot approve refunds.", 403)
    refund = (
        LineRefund.objects.select_for_update(of=("self",))
        .select_related("line__invoice")
        .get(pk=refund.pk)
    )
    if refund.status != RefundStatus.REQUESTED:
        raise DomainError("NOT_REQUESTED", "This refund is not waiting for approval.", 409)
    if refund.requested_by_id == by_user.pk and not by_user.is_superuser:
        raise DomainError("SELF_APPROVAL", "Someone else must approve your refund request.", 403)
    line = refund.line
    Invoice.objects.select_for_update(of=("self",)).get(pk=line.invoice_id)
    refund.status = RefundStatus.REQUESTED  # still requested while figures are computed
    figures = _refund_figures(line, refund.vendor_refund_amount, refund.refund_charge)
    refund.revenue_reversed = figures["revenue_reversed"]
    refund.vat_reversed = figures["vat_reversed"]
    refund.paid_for_line = figures["paid_for_line"]
    refund.customer_refund_amount = figures["customer_refund"]
    refund.customer_settlement = (
        CustomerSettlement.PENDING
        if figures["customer_refund"] > 0
        else CustomerSettlement.KEPT_AS_CREDIT
    )
    refund.vendor_refund_status = (
        VendorRefundStatus.PENDING
        if refund.vendor_refund_amount > 0
        else VendorRefundStatus.NOT_APPLICABLE
    )
    refund.status = RefundStatus.APPROVED
    refund.approved_by = by_user
    refund.approved_at = timezone.now()
    setattr(refund, "_audit_action", AuditAction.REFUND_APPROVE)
    refund.save()
    Notification.objects.filter(dedupe_key=f"refund-approval:{refund.pk}", is_read=False).update(
        is_read=True
    )
    return refund


@transaction.atomic
def reject_refund(refund: LineRefund, reason: str, by_user: Any) -> LineRefund:
    """Reject; the line returns to its previous status by itself."""
    from core.models import Notification

    if not by_user.has_perm("sales.approve_refund"):
        raise DomainError("FORBIDDEN", "You cannot reject refunds.", 403)
    refund = LineRefund.objects.select_for_update(of=("self",)).get(pk=refund.pk)
    if refund.status != RefundStatus.REQUESTED:
        raise DomainError("NOT_REQUESTED", "This refund is not waiting for approval.", 409)
    refund.status = RefundStatus.REJECTED
    refund.rejected_reason = reason or ""
    refund.approved_by = by_user
    setattr(refund, "_audit_action", AuditAction.REFUND_REJECT)
    refund.save()
    Notification.objects.filter(dedupe_key=f"refund-approval:{refund.pk}", is_read=False).update(
        is_read=True
    )
    return refund


@transaction.atomic
def pay_out_customer_refund(
    customer: Any, amount: Any, data: dict[str, Any], by_user: Any, refund: LineRefund | None = None
) -> CustomerRefundPayout:
    """Pay customer credit back (refund note `RFN-…`)."""
    from finance.services import money_account_for

    value = to_money(amount)
    if value <= 0:
        raise DomainError("AMOUNT_INVALID", "The amount must be more than zero.")
    if value > customer_credit(customer):
        raise DomainError("CREDIT_TOO_LOW", "That is more than the customer's credit.")
    method = data.get("method") or "CASH"
    account = money_account_for(
        data.get("paying_account_id") or getattr(data.get("paying_account"), "pk", None),
        method,
    )
    paid_on = as_date(data.get("paid_on")) or timezone.localdate()
    payout = CustomerRefundPayout.objects.create(
        number=next_document_number(DocType.REFUND_NOTE, paid_on),
        refund=refund,
        customer=customer,
        amount=value,
        paid_on=paid_on,
        method=method,
        paying_account=account,
        reference=data.get("reference", "") or "",
        paid_by=by_user,
    )
    if refund is not None:
        refund.customer_settlement = CustomerSettlement.PAID_OUT
        refund.save(update_fields=["customer_settlement", "updated_at"])
    return payout


def keep_refund_as_credit(refund: LineRefund, by_user: Any) -> LineRefund:
    """Mark the customer side as kept as credit (the money is already in customer credit)."""
    refund.customer_settlement = CustomerSettlement.KEPT_AS_CREDIT
    refund.save(update_fields=["customer_settlement", "updated_at"])
    return refund


# --------------------------------------------------------------------------- cancel, overdue, lists, share


@transaction.atomic
def cancel_invoice(
    invoice: Invoice, reason: str, vendor_charges: dict[Any, Any], by_user: Any
) -> Invoice:
    """Cancel a confirmed invoice with nothing settled; vendor cancellation charges stay owed (FR-040c)."""
    if not by_user.has_perm("sales.cancel_invoice"):
        raise DomainError("FORBIDDEN", "You cannot cancel invoices.", 403)
    invoice = Invoice.objects.select_for_update(of=("self",)).get(pk=invoice.pk)
    if invoice.state != InvoiceState.CONFIRMED:
        raise DomainError("NOT_CANCELLABLE", "Only confirmed invoices can be cancelled.", 409)
    if not (reason or "").strip():
        raise DomainError("REASON_REQUIRED", "Enter the reason for cancelling.")
    if (
        invoice.allocations.exists()
        or LineReissue.objects.filter(line__invoice=invoice).exists()
        or LineRefund.objects.filter(line__invoice=invoice)
        .exclude(status=RefundStatus.REJECTED)
        .exists()
    ):
        raise DomainError(
            "CANCEL_NOT_ALLOWED",
            "Invoices with payments, reissues or refunds cannot be cancelled.",
            409,
        )
    for line in invoice.lines.all():
        charge = vendor_charges.get(line.pk) or vendor_charges.get(str(line.pk))
        if charge not in (None, "") and line.vendor_id:
            value = to_money(charge)
            if value > (line.vendor_cost or ZERO):
                raise DomainError(
                    "CHARGE_TOO_HIGH", "The cancellation charge is more than the vendor cost."
                )
            line.vendor_cancellation_charge = value
            line.save(update_fields=["vendor_cancellation_charge", "updated_at"])
    invoice.state = InvoiceState.CANCELLED
    invoice.cancelled_at = timezone.now()
    invoice.cancelled_by = by_user
    invoice.cancel_reason = reason.strip()
    setattr(invoice, "_audit_action", AuditAction.CANCEL)
    invoice.save()
    return invoice


def notify_overdue_invoices(today: dt.date | None = None) -> int:
    """Notify invoice owners about overdue invoices (no customer reminder; overdue is derived)."""
    today = today or timezone.localdate()
    count = 0
    for invoice in (
        Invoice.objects.confirmed()
        .with_totals()
        .filter(due_date__lt=today, balance_due__gt=0)
        .select_related("owner", "customer")
    ):
        if notify(
            invoice.owner,
            NotificationKind.INVOICE_OVERDUE,
            f"Overdue: {invoice.number} – {invoice.customer}",
            f"/invoices/{invoice.pk}/",
            f"invoice-overdue:{invoice.pk}",
        ):
            count += 1
    return count


def lines_for_customer(customer: Any) -> Any:
    """Every booking line of the customer with its current status (FR-025)."""
    return (
        InvoiceLine.objects.filter(invoice__customer=customer, invoice__deleted_at__isnull=True)
        .exclude(invoice__state=InvoiceState.DRAFT)
        .with_amounts()
        .select_related("invoice", "vendor")
        .order_by("-invoice__issue_date", "position")
    )


def invoices_for_lead(lead: Any, user: Any) -> Any:
    """Invoices created from a lead, visible to the user, with totals."""
    return Invoice.objects.visible_to(user).filter(lead=lead).with_totals().order_by("-issue_date")


def lead_sales_by_owner(leads: Any, user: Any) -> dict[Any, Decimal]:
    """Confirmed invoice totals raised from `leads`, per lead owner, as `user` may see them.

    The CRM report's "won value": what each salesperson's won leads were invoiced for.
    """
    totals: dict[Any, Decimal] = {}
    rows = (
        Invoice.objects.visible_to(user)
        .confirmed()
        .filter(lead__in=leads)
        .with_totals()
        .values_list("lead__owner", "total")
    )
    for owner_id, total in rows:
        totals[owner_id] = totals.get(owner_id, ZERO) + total
    return {owner_id: to_money(total) for owner_id, total in totals.items()}


def share_token(kind: str, obj: Any) -> str:
    """Signed token for `/s/<kind>/<token>/` (30-day expiry is checked when opened)."""
    from core import sharing

    return sharing.sign(kind, obj.pk)


def share_link(document: Any) -> str:
    """Absolute signed link to the read-only share page of an invoice, receipt or refund note."""
    from core import sharing

    kind = {Invoice: "i", Payment: "r", CustomerRefundPayout: "n"}[type(document)]
    type(document).objects.filter(pk=document.pk).update(share_token_issued_at=timezone.now())
    return sharing.url(kind, document.pk)


def resolve_share_token(kind: str, token: str) -> Any:
    """The shared document, or None when the token is invalid or older than 30 days."""
    from core import sharing

    model = SHARE_KINDS.get(kind)
    pk = sharing.unsign(kind, token) if model is not None else None
    if pk is None:
        return None
    found: Any = model._default_manager.filter(pk=pk).first()
    return found


def share_document(document: Any, channels: list[str], by_user: Any) -> list[Any]:
    """Send the signed link by WhatsApp (template outside 24 h), SMS or email."""
    from messaging.services import share_document as send

    return send(document.customer, document, channels, by_user)


# --------------------------------------------------------------------------- repeat-service list (FR-029)


def repeat_candidates(service_type: str, travel_month: dt.date, user: Any) -> Any:
    """Latest CONFIRMED (not refunded/cancelled) line per customer of that type travelling in that month."""
    from django.db.models import Exists, OuterRef, Subquery

    from core.dates import month_bounds

    start, end = month_bounds(travel_month)
    visible = Invoice.objects.visible_to(user).filter(state=InvoiceState.CONFIRMED)
    base = InvoiceLine.objects.filter(
        service_type=service_type,
        travel_date__gte=start,
        travel_date__lte=end,
        invoice__in=visible,
    ).exclude(Exists(LineRefund.objects.filter(line=OuterRef("pk"), status=RefundStatus.APPROVED)))
    latest = (
        base.filter(invoice__customer=OuterRef("invoice__customer"))
        .order_by("-travel_date", "-pk")
        .values("pk")[:1]
    )
    return (
        base.filter(pk=Subquery(latest))
        .select_related("invoice__customer__owner", "invoice")
        .order_by("invoice__customer__name")
    )


def dashboard_counts(user: Any, today: dt.date) -> list[dict[str, Any]]:
    """Home-page cards."""
    invoices = Invoice.objects.visible_to(user).confirmed().with_totals()
    overdue = invoices.filter(due_date__lt=today, balance_due__gt=0)
    from django.db.models import Sum

    due = invoices.filter(balance_due__gt=0).aggregate(t=Sum("balance_due"))["t"] or ZERO
    invoices_url = reverse("sales:invoice-list")
    return [
        {
            "key": "overdue_invoices",
            "label": gettext_lazy("Overdue invoices"),
            "value": overdue.count(),
            "url": f"{invoices_url}?overdue=1",
        },
        {
            "key": "receivable",
            "label": gettext_lazy("Receivable"),
            "value": due,
            "url": f"{invoices_url}?status=UNPAID",
            "money": True,
        },
    ]


__all__ = ["Q"]


# ----------------------------------------------------------------- vendor-side figures (used by vendors.services)


def vendor_source_rows(vendor: Any) -> list[LedgerRow]:
    """Vendor-ledger rows that come from sales (research R17): costs, reissues, cancellations, refunds."""
    rows: list[LedgerRow] = []
    lines = InvoiceLine.objects.filter(
        vendor=vendor,
        vendor_cost__isnull=False,
        invoice__state__in=[InvoiceState.CONFIRMED, InvoiceState.CANCELLED],
    ).select_related("invoice__customer")
    for line in lines:
        invoice = line.invoice
        url = f"/invoices/{invoice.pk}/"
        assert line.vendor_cost is not None
        rows.append(
            LedgerRow(
                invoice.issue_date,
                "COST",
                f"{invoice.number} · {invoice.customer} · {line.description}",
                line.vendor_cost,
                url,
                order=1,
            )
        )
        if invoice.state == InvoiceState.CANCELLED and invoice.cancelled_at:
            reversed_amount = line.vendor_cost - (line.vendor_cancellation_charge or ZERO)
            rows.append(
                LedgerRow(
                    timezone.localdate(invoice.cancelled_at),
                    "CANCEL",
                    f"Cancelled {invoice.number} · {line.description}",
                    -reversed_amount,
                    url,
                    order=4,
                )
            )
    for r in LineReissue.objects.filter(
        line__vendor=vendor, line__invoice__state=InvoiceState.CONFIRMED
    ).select_related("line__invoice"):
        if r.vendor_cost:
            rows.append(
                LedgerRow(
                    r.reissued_on,
                    "REISSUE",
                    f"Reissue {r.line.invoice.number} · {r.line.description}",
                    r.vendor_cost,
                    f"/invoices/{r.line.invoice_id}/",
                    order=2,
                )
            )
    for refund in LineRefund.objects.filter(
        line__vendor=vendor, status=RefundStatus.APPROVED, vendor_refund_amount__gt=0
    ).select_related("line__invoice"):
        assert refund.approved_at is not None
        url = f"/invoices/{refund.line.invoice_id}/"
        rows.append(
            LedgerRow(
                timezone.localdate(refund.approved_at),
                "REFUND",
                f"Refund due from vendor · {refund.line.invoice.number} · {refund.line.description}",
                -refund.vendor_refund_amount,
                url,
                order=3,
            )
        )
        if (
            refund.vendor_refund_status == VendorRefundStatus.RECEIVED
            and refund.vendor_refund_settled_on
        ):
            rows.append(
                LedgerRow(
                    refund.vendor_refund_settled_on,
                    "REFUND_RECEIVED",
                    f"Refund received · {refund.line.invoice.number}",
                    refund.vendor_refund_amount,
                    url,
                    order=5,
                )
            )
    return rows


def vendor_services(vendor_ids: list[Any]) -> dict[Any, list[dict[str, Any]]]:
    """Per vendor: the services it supplied on confirmed invoices, most used first, with the
    number of invoices and the last issue date (one query for a whole page of vendors)."""
    result: dict[Any, list[dict[str, Any]]] = {}
    rows = (
        InvoiceLine.objects.filter(vendor_id__in=vendor_ids, invoice__state=InvoiceState.CONFIRMED)
        .values("vendor_id", "service_type")
        .annotate(invoices=Count("invoice", distinct=True), last_used=Max("invoice__issue_date"))
        .order_by("vendor_id", "-invoices", "service_type")
    )
    for row in rows:
        result.setdefault(row["vendor_id"], []).append(
            {**row, "label": ServiceType(row["service_type"]).label}
        )
    return result


def vendor_invoice_count(vendor: Any) -> int:
    """How many confirmed invoices use this vendor on at least one line."""
    return (
        Invoice.objects.filter(state=InvoiceState.CONFIRMED, lines__vendor=vendor)
        .distinct()
        .count()
    )


def vendor_has_lines(vendor: Any) -> bool:
    """Whether any invoice line names this vendor (drafts and deleted invoices too)."""
    return InvoiceLine.objects.filter(vendor=vendor).exists()


def clear_default_vendor(vendor: Any) -> None:
    """Remove the vendor as the default on every service; each change goes in the audit trail."""
    for item in ServiceItem.objects.filter(default_vendor=vendor):
        item.default_vendor = None
        item.save(update_fields=["default_vendor", "updated_at"])


def vendor_ids_supplying(service_type: str) -> Any:
    """Ids of the vendors that supplied this service on a confirmed invoice (a subquery)."""
    return (
        InvoiceLine.objects.filter(
            service_type=service_type, invoice__state=InvoiceState.CONFIRMED, vendor__isnull=False
        )
        .values("vendor_id")
        .distinct()
    )


def vendor_cost_items(vendor: Any) -> list[dict[str, Any]]:
    """Per line: what Musafir still owes on it before payments (cost + reissues − approved vendor refund)."""
    items = []
    lines = (
        InvoiceLine.objects.filter(
            vendor=vendor,
            vendor_cost__isnull=False,
            invoice__state__in=[InvoiceState.CONFIRMED, InvoiceState.CANCELLED],
        )
        .select_related("invoice__customer")
        .prefetch_related("reissues", "refunds", "expenses")
        .order_by("vendor_cost_due_date", "invoice__issue_date", "pk")
    )
    for line in lines:
        a = line_amounts(line)
        if line.invoice.state == InvoiceState.CANCELLED:
            amount = line.vendor_cancellation_charge or ZERO
        else:
            amount = a.current_vendor_cost - a.vendor_refund
        if amount <= 0:
            continue
        items.append(
            {
                "line": line,
                "amount": amount,
                "due_date": line.vendor_cost_due_date or line.invoice.issue_date,
            }
        )
    return items


def pending_vendor_refunds(vendor: Any = None) -> Any:
    """Approved refunds whose vendor side is still pending."""
    qs = LineRefund.objects.filter(
        status=RefundStatus.APPROVED, vendor_refund_status=VendorRefundStatus.PENDING
    )
    if vendor is not None:
        qs = qs.filter(line__vendor=vendor)
    return qs.select_related("line__invoice__customer", "line__vendor")


def line_for_vendor_allocation(line_id: Any, vendor: Any) -> InvoiceLine:
    """A confirmed line of this vendor (for vendor-payment allocations)."""
    line = InvoiceLine.objects.filter(
        pk=line_id, vendor=vendor, invoice__state=InvoiceState.CONFIRMED
    ).first()
    if line is None:
        raise DomainError("LINE_INVALID", "That line is not a confirmed line of this vendor.")
    return line


def get_refund_for_settlement(refund_id: Any) -> LineRefund:
    """An approved refund with a pending vendor side, locked."""
    refund = (
        LineRefund.objects.select_for_update(of=("self",))
        .select_related("line__vendor", "line__invoice")
        .filter(pk=refund_id)
        .first()
    )
    if (
        refund is None
        or refund.status != RefundStatus.APPROVED
        or refund.vendor_refund_status != VendorRefundStatus.PENDING
    ):
        raise DomainError("NOT_PENDING", "This vendor refund is not pending.", 409)
    return refund


# --------------------------------------------------------------------------- profit & loss sources (research R23)


@dataclass
class SalesFigures:
    """Sales and vendor costs by service type for a date range (no writes)."""

    sales: dict[str, Decimal]
    vendor_costs: dict[str, Decimal]
    vat_note: Decimal
    cost_missing_count: int


@dataclass
class FigureRow:
    """One row behind a P&L figure."""

    date: dt.date
    kind: str
    description: str
    amount: Decimal
    url: str


def _period_sources(start: dt.date, end: dt.date) -> dict[str, Any]:
    from django.db.models import F

    inv_filter: dict[str, Any] = {"invoice__deleted_at__isnull": True}
    lines = InvoiceLine.objects.filter(
        invoice__state=InvoiceState.CONFIRMED,
        invoice__issue_date__gte=start,
        invoice__issue_date__lte=end,
        **inv_filter,
    ).annotate(net=F("quantity") * F("unit_price") - F("discount"))
    cancelled = InvoiceLine.objects.filter(
        invoice__state=InvoiceState.CANCELLED,
        invoice__cancelled_at__date__gte=start,
        invoice__cancelled_at__date__lte=end,
        vendor_cancellation_charge__gt=0,
        **inv_filter,
    )
    line_filter = {f"line__{k}": v for k, v in inv_filter.items()}
    reissues = LineReissue.objects.filter(
        line__invoice__state=InvoiceState.CONFIRMED,
        reissued_on__gte=start,
        reissued_on__lte=end,
        **line_filter,
    )
    refunds = LineRefund.objects.filter(
        status=RefundStatus.APPROVED,
        approved_at__date__gte=start,
        approved_at__date__lte=end,
        **line_filter,
    )
    return {"lines": lines, "cancelled": cancelled, "reissues": reissues, "refunds": refunds}


def _group(qs: Any, type_field: str, amount_field: str) -> dict[str, Decimal]:
    from django.db.models import Sum

    out: dict[str, Decimal] = {}
    for row in qs.order_by().values(type_field).annotate(total=Sum(amount_field)):
        out[row[type_field]] = out.get(row[type_field], ZERO) + (row["total"] or ZERO)
    return out


def _merge(target: dict[str, Decimal], source: dict[str, Decimal], sign: int = 1) -> None:
    for key, value in source.items():
        target[key] = target.get(key, ZERO) + sign * to_money(value)


def sales_figures(start: dt.date, end: dt.date) -> SalesFigures:
    """Sales and vendor costs by service type, VAT note and vendor-cost-missing count (R23 table)."""
    from django.db.models import Sum

    src = _period_sources(start, end)
    sales: dict[str, Decimal] = {}
    costs: dict[str, Decimal] = {}
    _merge(sales, _group(src["lines"], "service_type", "net"))
    _merge(sales, _group(src["reissues"], "line__service_type", "customer_charge"))
    _merge(sales, _group(src["refunds"], "line__service_type", "revenue_reversed"), -1)
    _merge(
        costs, _group(src["lines"].filter(vendor_cost__isnull=False), "service_type", "vendor_cost")
    )
    _merge(costs, _group(src["cancelled"], "service_type", "vendor_cancellation_charge"))
    _merge(costs, _group(src["reissues"], "line__service_type", "vendor_cost"))
    _merge(costs, _group(src["refunds"], "line__service_type", "vendor_refund_amount"), -1)
    vat = (
        (src["lines"].aggregate(t=Sum("vat_amount"))["t"] or ZERO)
        + (src["reissues"].aggregate(t=Sum("vat_amount"))["t"] or ZERO)
        - (src["refunds"].aggregate(t=Sum("vat_reversed"))["t"] or ZERO)
    )
    missing = src["lines"].filter(vendor__isnull=False, vendor_cost__isnull=True).count()
    return SalesFigures(
        sales={k: v for k, v in sales.items() if v},
        vendor_costs={k: v for k, v in costs.items() if v},
        vat_note=to_money(vat),
        cost_missing_count=missing,
    )


def sales_figure_rows(
    figure: str, service_type: str | None, start: dt.date, end: dt.date
) -> list[FigureRow]:
    """The rows behind one figure (drill-down); they add up to it (SC-009)."""
    src = _period_sources(start, end)
    rows: list[FigureRow] = []

    def keep(st: str) -> bool:
        return service_type in (None, "", st)

    if figure == "sales":
        for line in src["lines"].select_related("invoice__customer"):
            if keep(line.service_type):
                rows.append(
                    FigureRow(
                        line.invoice.issue_date,
                        "Invoice line",
                        f"{line.invoice.number} · {line.description} · {line.invoice.customer}",
                        to_money(line.net),
                        f"/invoices/{line.invoice_id}/",
                    )
                )
        for r in src["reissues"].select_related("line__invoice"):
            if keep(r.line.service_type) and r.customer_charge:
                rows.append(
                    FigureRow(
                        r.reissued_on,
                        "Reissue charge",
                        f"{r.line.invoice.number} · {r.line.description}",
                        r.customer_charge,
                        f"/invoices/{r.line.invoice_id}/",
                    )
                )
        for r in src["refunds"].select_related("line__invoice"):
            if keep(r.line.service_type) and r.revenue_reversed:
                rows.append(
                    FigureRow(
                        timezone.localdate(r.approved_at),
                        "Refund",
                        f"{r.line.invoice.number} · {r.line.description}",
                        -r.revenue_reversed,
                        f"/invoices/{r.line.invoice_id}/",
                    )
                )
    elif figure == "vendor_costs":
        for line in (
            src["lines"].filter(vendor_cost__isnull=False).select_related("invoice", "vendor")
        ):
            if keep(line.service_type):
                rows.append(
                    FigureRow(
                        line.invoice.issue_date,
                        "Vendor cost",
                        f"{line.invoice.number} · {line.description} · {line.vendor}",
                        line.vendor_cost,
                        f"/invoices/{line.invoice_id}/",
                    )
                )
        for line in src["cancelled"].select_related("invoice", "vendor"):
            if keep(line.service_type):
                assert line.invoice.cancelled_at is not None
                rows.append(
                    FigureRow(
                        timezone.localdate(line.invoice.cancelled_at),
                        "Cancellation charge",
                        f"{line.invoice.number} · {line.vendor}",
                        line.vendor_cancellation_charge or ZERO,
                        f"/invoices/{line.invoice_id}/",
                    )
                )
        for r in src["reissues"].select_related("line__invoice"):
            if keep(r.line.service_type) and r.vendor_cost:
                rows.append(
                    FigureRow(
                        r.reissued_on,
                        "Reissue vendor cost",
                        f"{r.line.invoice.number} · {r.line.description}",
                        r.vendor_cost,
                        f"/invoices/{r.line.invoice_id}/",
                    )
                )
        for r in src["refunds"].select_related("line__invoice"):
            if keep(r.line.service_type) and r.vendor_refund_amount:
                rows.append(
                    FigureRow(
                        timezone.localdate(r.approved_at),
                        "Vendor refund",
                        f"{r.line.invoice.number} · {r.line.description}",
                        -r.vendor_refund_amount,
                        f"/invoices/{r.line.invoice_id}/",
                    )
                )
    elif figure == "cost_missing":
        for line in (
            src["lines"]
            .filter(vendor__isnull=False, vendor_cost__isnull=True)
            .select_related("invoice", "vendor")
        ):
            rows.append(
                FigureRow(
                    line.invoice.issue_date,
                    "Vendor cost missing",
                    f"{line.invoice.number} · {line.description} · {line.vendor}",
                    ZERO,
                    f"/invoices/{line.invoice_id}/lines/{line.pk}/vendor-cost/",
                )
            )
    rows.sort(key=lambda r: r.date)
    return rows


def line_for_expense(line_id: Any, user: Any) -> InvoiceLine:
    """A line on a CONFIRMED invoice in the user's scope, or LINE_NOT_LINKABLE."""
    line = (
        InvoiceLine.objects.filter(
            pk=line_id,
            invoice__state=InvoiceState.CONFIRMED,
            invoice__in=Invoice.objects.visible_to(user),
        )
        .select_related("invoice")
        .first()
    )
    if line is None:
        raise DomainError("LINE_NOT_LINKABLE", "Choose a line on a confirmed invoice you can see.")
    return line


def search_lines_for_expense(q: str, user: Any) -> Any:
    """Lines on confirmed invoices in scope matching invoice number, customer, PNR or ticket number."""
    from django.db.models import Q as _Q

    return (
        InvoiceLine.objects.filter(
            invoice__state=InvoiceState.CONFIRMED, invoice__in=Invoice.objects.visible_to(user)
        )
        .filter(
            _Q(invoice__number__icontains=q)
            | _Q(invoice__customer__name__icontains=q)
            | _Q(pnr__iexact=q)
            | _Q(ticket_no__iexact=q)
        )
        .select_related("invoice__customer")[:10]
    )


def service_sales(item: ServiceItem, user: Any, recent: int = 10) -> dict[str, Any]:
    """What one service has sold on the confirmed invoices this user may see: invoice count,
    units, sold value after approved refunds, average price per unit, last sale date and the
    latest lines (newest first)."""
    from django.db.models import F, Sum

    invoices = Invoice.objects.visible_to(user).confirmed()
    lines = InvoiceLine.objects.filter(service_item=item, invoice__in=invoices)
    totals = lines.with_amounts().aggregate(
        invoices=Count("invoice", distinct=True),
        units=Sum("quantity"),
        sold=Sum(F("current_total") - F("revenue_reversed")),
        last_sold=Max("invoice__issue_date"),
    )
    units = totals["units"] or 0
    sold = to_money(totals["sold"] or ZERO)
    latest = (
        lines.with_amounts()
        .select_related("invoice__customer")
        .order_by("-invoice__issue_date", "-pk")[:recent]
    )
    return {
        "invoices": totals["invoices"],
        "units": units,
        "sold": sold,
        "average": to_money(sold / units) if units else None,
        "last_sold": totals["last_sold"],
        "lines": list(latest),
    }


def can_delete_service(item: ServiceItem) -> bool:
    """Only a service no invoice line uses (drafts and deleted invoices count) can be deleted;
    a used one is turned off (`is_active`) instead, so old lines keep pointing at it."""
    return not InvoiceLine.objects.filter(service_item=item).exists()


@transaction.atomic
def delete_service(item: ServiceItem, by_user: Any) -> None:
    """Soft-delete a service added by mistake (kept in the database and the audit trail)."""
    item = ServiceItem.objects.select_for_update().get(pk=item.pk)
    if not can_delete_service(item):
        raise DomainError(
            "SERVICE_IN_USE",
            str(
                gettext_lazy(
                    "This service is used on invoices, so it can't be deleted. "
                    "To stop using it, turn off Active instead."
                )
            ),
        )
    item.soft_delete(by_user)
