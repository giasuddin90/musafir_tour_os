"""Finance services (contracts/services.md finance.services)."""

from __future__ import annotations

from typing import Any

from django.urls import reverse
from django.utils.translation import gettext_lazy

from core.exceptions import DomainError
from finance.constants import METHOD_TO_KIND
from finance.models import MoneyAccount


def money_account_for(account_id: Any, method: str, branch: Any) -> MoneyAccount:
    """Return the account if active, allowed for the branch and of the method's kind.

    Raises `DomainError("ACCOUNT_METHOD_MISMATCH")` otherwise (used by sales and vendors).
    """
    account = MoneyAccount.objects.filter(pk=account_id).first() if account_id else None
    kind = METHOD_TO_KIND.get(method)
    if (
        account is None
        or not account.is_active
        or kind is None
        or account.kind != kind
        or (account.branch_id is not None and branch is not None and account.branch_id != branch.pk)
    ):
        raise DomainError(
            "ACCOUNT_METHOD_MISMATCH",
            "Choose an active money account of the right kind for this payment method and branch.",
        )
    return account


# --------------------------------------------------------------------------- expenses (FR-055, research R23)


def _check_category_and_account(category: Any, account: Any, branch: Any) -> None:
    if category is None or not category.is_active:
        raise DomainError("CATEGORY_INACTIVE", "Choose an active category.")
    if (
        account is None
        or not account.is_active
        or (account.branch_id and branch is not None and account.branch_id != branch.pk)
    ):
        raise DomainError(
            "ACCOUNT_NOT_ALLOWED", "Choose an active money account allowed for this branch."
        )


def possible_duplicate_expenses(
    spent_on: Any, amount: Any, category: Any, payee: str, exclude: Any = None
) -> Any:
    """Same date, amount, category and payee (case-insensitive) among non-deleted expenses — a warning only."""
    from core.money import to_money
    from finance.models import Expense

    qs = Expense.objects.filter(
        spent_on=spent_on,
        amount=to_money(amount),
        category=category,
        payee__iexact=(payee or "").strip(),
    )
    if exclude is not None:
        qs = qs.exclude(pk=exclude.pk)
    return qs


def record_expense(data: dict[str, Any], receipt: Any = None, by_user: Any = None) -> Any:
    """Validate, number (`EXP-…`) and save an expense; audited."""
    from django.db import transaction
    from django.utils import timezone

    from core.constants import DocType
    from core.money import to_money
    from core.services import next_document_number
    from finance.models import Expense

    with transaction.atomic():
        branch = data.get("branch") or getattr(by_user, "branch", None)
        if branch is None:
            from company.models import Branch

            branch = Branch.objects.filter(is_active=True).first()
        category = data.get("category")
        account = data.get("paid_from")
        _check_category_and_account(category, account, branch)
        amount = to_money(data.get("amount"))
        if amount <= 0:
            raise DomainError("AMOUNT_INVALID", "The amount must be more than zero.")
        spent_on = data.get("spent_on") or timezone.localdate()
        if spent_on > timezone.localdate():
            raise DomainError("DATE_IN_FUTURE", "The expense date cannot be in the future.")
        line = None
        if data.get("invoice_line"):
            from sales.services import line_for_expense

            line = line_for_expense(
                getattr(data["invoice_line"], "pk", data["invoice_line"]), by_user
            )
        return Expense.objects.create(
            number=next_document_number(DocType.EXPENSE, branch, spent_on),
            spent_on=spent_on,
            category=category,
            amount=amount,
            paid_from=account,
            payee=(data.get("payee") or "").strip(),
            note=data.get("note", "") or "",
            receipt=receipt or "",
            invoice_line=line,
            branch=branch,
            owner=by_user,
        )


def update_expense(expense: Any, data: dict[str, Any], by_user: Any) -> Any:
    """Edit (audited with old and new values)."""
    from django.utils import timezone

    from core.money import to_money

    category = data.get("category", expense.category)
    account = data.get("paid_from", expense.paid_from)
    if category != expense.category or account != expense.paid_from:
        _check_category_and_account(category, account, expense.branch)
    expense.category = category
    expense.paid_from = account
    expense.amount = to_money(data.get("amount", expense.amount))
    if expense.amount <= 0:
        raise DomainError("AMOUNT_INVALID", "The amount must be more than zero.")
    expense.spent_on = data.get("spent_on", expense.spent_on)
    if expense.spent_on > timezone.localdate():
        raise DomainError("DATE_IN_FUTURE", "The expense date cannot be in the future.")
    expense.payee = (data.get("payee", expense.payee) or "").strip()
    expense.note = data.get("note", expense.note) or ""
    if "invoice_line" in data:
        if data["invoice_line"]:
            from sales.services import line_for_expense

            expense.invoice_line = line_for_expense(
                getattr(data["invoice_line"], "pk", data["invoice_line"]), by_user
            )
        else:
            expense.invoice_line = None
    if data.get("receipt"):
        expense.receipt = data["receipt"]
    expense.save()
    return expense


def delete_expense(expense: Any, by_user: Any) -> None:
    """Soft delete (left out of every report, restorable)."""
    expense.soft_delete(by_user)


def restore_expense(expense: Any, by_user: Any) -> Any:
    """Bring a deleted expense back."""
    expense.restore()
    return expense


def linked_expense_total(line_ref: str = "pk") -> Any:
    """Σ amount of non-deleted expenses linked to the outer invoice line (FR-059)."""
    from decimal import Decimal

    from django.db import models
    from django.db.models import OuterRef, Subquery, Sum, Value
    from django.db.models.functions import Coalesce

    from finance.models import Expense

    dec = models.DecimalField(max_digits=14, decimal_places=2)
    sub = (
        Expense.objects.filter(invoice_line=OuterRef(line_ref))
        .order_by()
        .values("invoice_line")
        .annotate(total=Sum("amount", output_field=dec))
        .values("total")[:1]
    )
    return Coalesce(
        Subquery(sub, output_field=dec), Value(Decimal("0.00"), output_field=dec), output_field=dec
    )


def expense_summary(user: Any, filtered: Any, today: Any) -> dict[str, Any]:
    """Figures for the expense list's summary strip and tabs; calculated, never stored.

    `filtered` is the list's own queryset (current tab and filters). The other figures cover
    every non-deleted expense the user may see, so they don't move as filters change.
    """
    from decimal import Decimal

    from django.db.models import Count, Q, Sum

    from core.dates import month_bounds
    from finance.models import Expense

    zero = Decimal("0.00")
    start, end = month_bounds(today)
    in_month = Q(spent_on__gte=start, spent_on__lte=end)
    no_receipt = Q(receipt="")
    base = Expense.objects.visible_to(user).aggregate(
        active_count=Count("pk"),
        month_count=Count("pk", filter=in_month),
        month_total=Sum("amount", filter=in_month),
        missing_receipt_count=Count("pk", filter=no_receipt),
        missing_receipt_total=Sum("amount", filter=no_receipt),
    )
    shown = filtered.order_by().aggregate(filtered_count=Count("pk"), filtered_total=Sum("amount"))
    deleted = Expense.all_objects.visible_to(user).filter(deleted_at__isnull=False).count()
    return {
        "month_start": start,
        "active_count": base["active_count"],
        "month_count": base["month_count"],
        "month_total": base["month_total"] or zero,
        "missing_receipt_count": base["missing_receipt_count"],
        "missing_receipt_total": base["missing_receipt_total"] or zero,
        "filtered_count": shown["filtered_count"],
        "filtered_total": shown["filtered_total"] or zero,
        "deleted_count": deleted,
    }


def dashboard_counts(user: Any, today: Any) -> list[dict[str, Any]]:
    """Home-page card for profit viewers: this month's net profit."""
    from core.dates import month_bounds
    from finance.reports import profit_and_loss

    start, end = month_bounds(today)
    report = profit_and_loss(start, end, user)
    return [
        {
            "key": "net_profit",
            "label": gettext_lazy("Net profit this month"),
            "value": report.current.net_profit,
            "url": reverse("finance:profit-loss"),
            "money": True,
        }
    ]


def expense_report(*args: Any, **kwargs: Any) -> Any:
    """See `finance.reports.expense_report`."""
    from finance.reports import expense_report as run

    return run(*args, **kwargs)


def profit_and_loss(*args: Any, **kwargs: Any) -> Any:
    """See `finance.reports.profit_and_loss`."""
    from finance.reports import profit_and_loss as run

    return run(*args, **kwargs)


def profit_and_loss_rows(*args: Any, **kwargs: Any) -> Any:
    """See `finance.reports.profit_and_loss_rows`."""
    from finance.reports import profit_and_loss_rows as run

    return run(*args, **kwargs)
