"""SQL annotations for derived invoice and line figures (SQLite and PostgreSQL alike)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.apps import apps
from django.db import models
from django.db.models import Case, Count, Exists, F, OuterRef, Q, Subquery, Sum, Value, When
from django.db.models.functions import Coalesce, Greatest
from django.utils import timezone

from sales.constants import (
    CustomerPaymentMethod,
    InvoiceState,
    InvoiceStatus,
    LineStatus,
    RefundStatus,
)

DEC = models.DecimalField(max_digits=14, decimal_places=2)
ZERO = Value(Decimal("0.00"), output_field=DEC)


def sum_of(qs: Any, group_field: str, expr: Any) -> Any:
    """Coalesce(Subquery(SUM(expr) grouped by group_field), 0)."""
    sub = (
        qs.order_by()
        .values(group_field)
        .annotate(total=Sum(expr, output_field=DEC))
        .values("total")[:1]
    )
    return Coalesce(Subquery(sub, output_field=DEC), ZERO, output_field=DEC)


def count_of(qs: Any, group_field: str) -> Any:
    """Coalesce(Subquery(COUNT(*)), 0)."""
    sub = qs.order_by().values(group_field).annotate(c=Count("pk")).values("c")[:1]
    return Coalesce(
        Subquery(sub, output_field=models.IntegerField()),
        Value(0),
        output_field=models.IntegerField(),
    )


def linked_expenses_expr(line_ref: str = "pk") -> Any:
    """Σ non-deleted finance.Expense linked to the outer line (0 before the finance app has expenses)."""
    try:
        from finance.services import linked_expense_total
    except ImportError:  # pragma: no cover
        return ZERO
    try:
        apps.get_model("finance", "Expense")
    except LookupError:  # pragma: no cover - finance.Expense always exists in Release 1
        return ZERO
    return linked_expense_total(line_ref)


def annotate_invoice_totals(qs: Any) -> Any:
    """Invoice annotations matching `sales.amounts.invoice_totals`."""
    from sales.models import InvoiceLine, LineRefund, LineReissue, PaymentAllocation

    lines = InvoiceLine.objects.filter(invoice=OuterRef("pk"))
    reissues = LineReissue.objects.filter(line__invoice=OuterRef("pk"))
    approved = LineRefund.objects.filter(line__invoice=OuterRef("pk"), status=RefundStatus.APPROVED)
    allocations = PaymentAllocation.objects.filter(invoice=OuterRef("pk"))
    today = timezone.localdate()
    qs = qs.annotate(
        subtotal=sum_of(lines, "invoice", F("quantity") * F("unit_price")),
        discount_total=sum_of(lines, "invoice", F("discount")),
        line_vat=sum_of(lines, "invoice", F("vat_amount")),
        reissue_total=sum_of(reissues, "line__invoice", F("customer_charge")),
        reissue_vat=sum_of(reissues, "line__invoice", F("vat_amount")),
        refund_reversal_total=sum_of(approved, "line__invoice", F("revenue_reversed")),
        refund_vat=sum_of(approved, "line__invoice", F("vat_reversed")),
        moved_to_credit=sum_of(approved, "line__invoice", F("customer_refund_amount")),
        allocated=sum_of(allocations, "invoice", F("amount")),
        line_count=count_of(lines, "invoice"),
        refunded_line_count=count_of(approved, "line__invoice"),
    )
    qs = qs.annotate(
        vat_amount=models.ExpressionWrapper(
            F("line_vat") + F("reissue_vat") - F("refund_vat"), output_field=DEC
        ),
        amount_settled=models.ExpressionWrapper(
            F("allocated") - F("moved_to_credit"), output_field=DEC
        ),
    )
    qs = qs.annotate(
        total=models.ExpressionWrapper(
            F("subtotal")
            - F("discount_total")
            + F("reissue_total")
            - F("refund_reversal_total")
            + F("vat_amount"),
            output_field=DEC,
        )
    )
    qs = qs.annotate(
        balance_due=Case(
            When(state=InvoiceState.CANCELLED, then=ZERO),
            default=Greatest(F("total") - F("amount_settled"), ZERO, output_field=DEC),
            output_field=DEC,
        )
    )
    return qs.annotate(
        status=Case(
            When(state=InvoiceState.DRAFT, then=Value(InvoiceStatus.DRAFT)),
            When(state=InvoiceState.CANCELLED, then=Value(InvoiceStatus.CANCELLED)),
            When(
                Q(line_count__gt=0, refunded_line_count=F("line_count"), balance_due=0),
                then=Value(InvoiceStatus.REFUNDED),
            ),
            When(balance_due=0, then=Value(InvoiceStatus.PAID)),
            When(amount_settled__gt=0, then=Value(InvoiceStatus.PARTIALLY_PAID)),
            default=Value(InvoiceStatus.UNPAID),
            output_field=models.CharField(),
        ),
        is_overdue=Case(
            When(
                Q(state=InvoiceState.CONFIRMED, due_date__lt=today, balance_due__gt=0),
                then=Value(True),
            ),
            default=Value(False),
            output_field=models.BooleanField(),
        ),
    )


def annotate_line_amounts(qs: Any) -> Any:
    """Line annotations matching `sales.amounts.line_amounts`."""
    from sales.models import LineRefund, LineReissue

    reissues = LineReissue.objects.filter(line=OuterRef("pk"))
    approved = LineRefund.objects.filter(line=OuterRef("pk"), status=RefundStatus.APPROVED)
    requested = LineRefund.objects.filter(line=OuterRef("pk"), status=RefundStatus.REQUESTED)
    qs = qs.annotate(
        line_total=models.ExpressionWrapper(
            F("quantity") * F("unit_price") - F("discount"), output_field=DEC
        ),
        reissue_charges=sum_of(reissues, "line", F("customer_charge")),
        reissue_vat=sum_of(reissues, "line", F("vat_amount")),
        reissue_vendor_cost=sum_of(reissues, "line", F("vendor_cost")),
        reissue_count=count_of(reissues, "line"),
        revenue_reversed=sum_of(approved, "line", F("revenue_reversed")),
        vat_reversed=sum_of(approved, "line", F("vat_reversed")),
        vendor_refund=sum_of(approved, "line", F("vendor_refund_amount")),
        has_approved_refund=Exists(approved),
        has_requested_refund=Exists(requested),
        linked_expenses=linked_expenses_expr("pk"),
    )
    qs = qs.annotate(
        current_total=models.ExpressionWrapper(
            F("line_total") + F("reissue_charges"), output_field=DEC
        ),
        current_vendor_cost=models.ExpressionWrapper(
            Coalesce(F("vendor_cost"), ZERO, output_field=DEC) + F("reissue_vendor_cost"),
            output_field=DEC,
        ),
    )
    return qs.annotate(
        current_gross=models.ExpressionWrapper(
            F("current_total") + F("vat_amount") + F("reissue_vat"), output_field=DEC
        ),
        profit=Case(
            When(
                invoice__state=InvoiceState.CANCELLED,
                then=models.ExpressionWrapper(
                    -Coalesce(F("vendor_cancellation_charge"), ZERO, output_field=DEC)
                    - F("linked_expenses"),
                    output_field=DEC,
                ),
            ),
            default=models.ExpressionWrapper(
                (F("current_total") - F("revenue_reversed"))
                - (F("current_vendor_cost") - F("vendor_refund"))
                - F("linked_expenses"),
                output_field=DEC,
            ),
            output_field=DEC,
        ),
        status=Case(
            When(invoice__state=InvoiceState.DRAFT, then=Value(LineStatus.DRAFT)),
            When(invoice__state=InvoiceState.CANCELLED, then=Value(LineStatus.CANCELLED)),
            When(has_approved_refund=True, then=Value(LineStatus.REFUNDED)),
            When(has_requested_refund=True, then=Value(LineStatus.REFUND_PENDING)),
            When(reissue_count__gt=0, then=Value(LineStatus.REISSUED)),
            default=Value(LineStatus.CONFIRMED),
            output_field=models.CharField(),
        ),
    )


def invoice_summary(qs: Any, today: Any) -> dict[str, Any]:
    """Figures for the invoice list's summary strip, from a `with_totals()` queryset.

    Outstanding and overdue cover confirmed invoices; "this month" is confirmed invoices
    issued from the 1st up to today.
    """
    confirmed = Q(state=InvoiceState.CONFIRMED)
    owing = confirmed & Q(balance_due__gt=0)
    this_month = confirmed & Q(issue_date__gte=today.replace(day=1), issue_date__lte=today)
    return dict(
        qs.order_by().aggregate(
            outstanding=Coalesce(Sum("balance_due", filter=owing), ZERO, output_field=DEC),
            outstanding_count=Count("pk", filter=owing),
            overdue=Coalesce(Sum("balance_due", filter=Q(is_overdue=True)), ZERO, output_field=DEC),
            overdue_count=Count("pk", filter=Q(is_overdue=True)),
            month_total=Coalesce(Sum("total", filter=this_month), ZERO, output_field=DEC),
            month_count=Count("pk", filter=this_month),
            drafts=Count("pk", filter=Q(state=InvoiceState.DRAFT)),
        )
    )


def payment_summary(qs: Any, today: Any) -> dict[str, Any]:
    """Money received today, in the last 7 days and this month, from a payment queryset.

    Payments made from customer credit move money already held, so they are not counted.
    """
    received = ~Q(method=CustomerPaymentMethod.CUSTOMER_CREDIT)
    on_today = received & Q(received_on=today)
    week = received & Q(received_on__gt=today - dt.timedelta(days=7), received_on__lte=today)
    month = received & Q(received_on__gte=today.replace(day=1), received_on__lte=today)
    return dict(
        qs.order_by().aggregate(
            today=Coalesce(Sum("amount", filter=on_today), ZERO, output_field=DEC),
            today_count=Count("pk", filter=on_today),
            week=Coalesce(Sum("amount", filter=week), ZERO, output_field=DEC),
            week_count=Count("pk", filter=week),
            month=Coalesce(Sum("amount", filter=month), ZERO, output_field=DEC),
            month_count=Count("pk", filter=month),
        )
    )


def refund_summary(qs: Any) -> dict[str, Any]:
    """Counts and amounts for the three refund queues, from a refund queryset."""
    requested = Q(status=RefundStatus.REQUESTED)
    to_settle = Q(status=RefundStatus.APPROVED, customer_settlement="PENDING")
    vendor = Q(vendor_refund_status="PENDING")
    return dict(
        qs.order_by().aggregate(
            requested=Count("pk", filter=requested),
            to_settle=Count("pk", filter=to_settle),
            to_settle_amount=Coalesce(
                Sum("customer_refund_amount", filter=to_settle), ZERO, output_field=DEC
            ),
            vendor_pending=Count("pk", filter=vendor),
            vendor_pending_amount=Coalesce(
                Sum("vendor_refund_amount", filter=vendor), ZERO, output_field=DEC
            ),
        )
    )
