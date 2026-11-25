"""Accounts JSON (contracts/ajax.md Accounts)."""

from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, JsonResponse
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_GET

from core.mixins import json_error
from finance.models import ExpenseCategory
from finance.services import possible_duplicate_expenses


@login_required
@require_GET
def expense_duplicate_check(request: HttpRequest) -> JsonResponse:
    """GET `/api/expenses/duplicate-check/` — a warning only."""
    if not request.user.has_perm("finance.add_expense"):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    g = request.GET
    category = ExpenseCategory.objects.filter(pk=g.get("category") or 0).first()
    day = parse_date(g.get("spent_on", "") or "")
    try:
        found = (
            possible_duplicate_expenses(day, g.get("amount"), category, g.get("payee", "")).first()
            if day and category
            else None
        )
    except ValueError:
        found = None
    if found is None:
        return JsonResponse({"ok": True, "duplicate": False, "expense": None})
    return JsonResponse(
        {
            "ok": True,
            "duplicate": True,
            "expense": {
                "number": found.number,
                "amount": f"{found.amount:.2f}",
                "date": found.spent_on.isoformat(),
                "url": f"/accounts/expenses/{found.pk}/",
            },
        }
    )


@login_required
@require_GET
def invoice_line_search(request: HttpRequest) -> JsonResponse:
    """GET `/api/invoice-lines/search/?q=` — lines on confirmed invoices in scope."""
    from sales.services import search_lines_for_expense

    if not request.user.has_perm("finance.add_expense"):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    q = request.GET.get("q", "").strip()
    if len(q) < 2:
        return JsonResponse({"ok": True, "results": []})
    rows = [
        {
            "id": line.pk,
            "label": f"{line.invoice.number} · {line.description} · {line.invoice.customer}",
            "invoice_url": f"/invoices/{line.invoice_id}/",
        }
        for line in search_lines_for_expense(q, request.user)
    ]
    return JsonResponse({"ok": True, "results": rows})
