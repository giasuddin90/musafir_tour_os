"""Invoice-screen JSON (contracts/ajax.md Invoice screen, Payments)."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_GET, require_POST

from core.exceptions import DomainError
from core.mixins import json_error
from sales import services
from sales.models import Invoice, ServiceItem
from vendors.models import Vendor


def money(value: Any) -> str | None:
    """Decimal → "80000.00"."""
    return None if value is None else f"{Decimal(value):.2f}"


def _json(request: HttpRequest) -> dict[str, Any]:
    try:
        data: dict[str, Any] = json.loads(request.body or b"{}")
        return data
    except json.JSONDecodeError:
        return {}


@login_required
@require_GET
def service_search(request: HttpRequest) -> JsonResponse:
    """GET `/api/services/search/?q=`."""
    if not request.user.has_perm("sales.add_invoice"):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    cost = services.can_see_cost(request.user)
    rows = []
    for s in ServiceItem.objects.filter(
        is_active=True, name__icontains=request.GET.get("q", "")
    ).select_related("default_vendor")[:10]:
        row: dict[str, Any] = {
            "id": s.pk,
            "name": s.name,
            "service_type": s.service_type,
            "default_price": money(s.default_price),
        }
        if cost:
            row["default_vendor"] = (
                {"id": str(s.default_vendor_id), "name": s.default_vendor.name}
                if s.default_vendor
                else None
            )
        rows.append(row)
    return JsonResponse({"ok": True, "results": rows})


@login_required
@require_GET
def vendor_search(request: HttpRequest) -> JsonResponse:
    """GET `/api/vendors/search/?q=&type=`."""
    if not request.user.has_perm("sales.view_cost_price"):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    qs = Vendor.objects.active().filter(name__icontains=request.GET.get("q", ""))
    if request.GET.get("type"):
        qs = qs.filter(vendor_type=request.GET["type"])
    return JsonResponse(
        {
            "ok": True,
            "results": [{"id": str(v.pk), "name": v.name, "type": v.vendor_type} for v in qs[:10]],
        }
    )


@login_required
@require_POST
def invoice_price(request: HttpRequest) -> JsonResponse:
    """POST `/api/invoices/price/` — no writes."""
    if not request.user.has_perm("sales.add_invoice"):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    from customers.models import Customer

    data = _json(request)
    customer = (
        Customer.objects.visible_to(request.user).filter(pk=data.get("customer_id")).first()
        if data.get("customer_id")
        else None
    )
    try:
        priced = services.price_invoice(customer, data.get("lines") or [], request.user)
    except (DomainError, ValueError) as err:
        if isinstance(err, DomainError):
            return JsonResponse({"ok": False, **err.as_dict()}, status=err.status_code)
        return json_error("VALIDATION_ERROR", str(err))
    cost = services.can_see_cost(request.user)
    lines = []
    for line in priced.lines:
        row: dict[str, Any] = {
            "line_total": money(line.line_total),
            "vat_amount": money(line.vat_amount),
        }
        if cost:
            row["profit"] = money(line.profit)
        lines.append(row)
    return JsonResponse(
        {
            "ok": True,
            "subtotal": money(priced.subtotal),
            "discount_total": money(priced.discount_total),
            "vat_applies": priced.vat_applies,
            "vat_rate": money(priced.vat_rate),
            "vat_amount": money(priced.vat_amount),
            "total": money(priced.total),
            "customer_credit_available": money(priced.customer_credit_available),
            "lines": lines,
            "warnings": priced.warnings,
        }
    )


def _line(request: HttpRequest, pk: Any, line_id: int) -> Any:
    invoice = Invoice.objects.visible_to(request.user).filter(pk=pk).first()
    return (
        invoice.lines.filter(pk=line_id).select_related("invoice", "vendor").first()
        if invoice
        else None
    )


@login_required
@require_POST
def reissue_preview(request: HttpRequest, pk: Any, line_id: int) -> JsonResponse:
    """POST `/api/invoices/<uuid>/lines/<id>/reissue-preview/`."""
    if not request.user.has_perm("sales.reissue_invoiceline"):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    line = _line(request, pk, line_id)
    if line is None:
        return json_error("NOT_FOUND", "Line not found.", 404)
    data = _json(request)
    try:
        r = services.reissue_preview(line, data.get("vendor_cost"), data.get("customer_charge"))
    except ValueError as err:
        return json_error("VALIDATION_ERROR", str(err))
    body: dict[str, Any] = {
        "ok": True,
        "invoice_total_after": money(r["invoice_total_after"]),
        "balance_due_after": money(r["balance_due_after"]),
        "status_after": r["status_after"],
        "vat_amount": money(r["vat_amount"]),
    }
    if services.can_see_cost(request.user):
        body["line_profit_after"] = money(r["line_profit_after"])
        if "vendor_balance_after" in r:
            body["vendor_balance_after"] = money(r["vendor_balance_after"])
    return JsonResponse(body)


@login_required
@require_POST
def refund_preview(request: HttpRequest, pk: Any, line_id: int) -> JsonResponse:
    """POST `/api/invoices/<uuid>/lines/<id>/refund-preview/`."""
    if not request.user.has_perm("sales.request_refund"):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    line = _line(request, pk, line_id)
    if line is None:
        return json_error("NOT_FOUND", "Line not found.", 404)
    data = _json(request)
    try:
        r = services.refund_preview(
            line, data.get("vendor_refund_amount"), data.get("refund_charge")
        )
    except DomainError as err:
        return JsonResponse({"ok": False, **err.as_dict()}, status=err.status_code)
    except ValueError as err:
        return json_error("VALIDATION_ERROR", str(err))
    body: dict[str, Any] = {
        "ok": True,
        **{
            k: money(r[k])
            for k in (
                "line_current_total",
                "paid_for_line",
                "revenue_reversed",
                "customer_refund",
                "customer_still_owes",
            )
        },
        "status_after": r["status_after"],
    }
    if services.can_see_cost(request.user):
        body["vendor_penalty"] = money(r["vendor_penalty"])
        body["line_profit_after"] = money(r["line_profit_after"])
    return JsonResponse(body)


@login_required
@require_GET
def payment_duplicate_check(request: HttpRequest) -> JsonResponse:
    """GET `/api/payments/duplicate-check/?method=&reference=`."""
    if not (
        request.user.has_perm("sales.add_payment")
        or request.user.has_perm("vendors.add_vendorpayment")
    ):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    rows = services.possible_duplicate_payments(
        request.GET.get("method", ""), request.GET.get("reference", "")
    )
    if not rows:
        return JsonResponse({"ok": True, "duplicate": False, "payment": None})
    first = rows[0]
    return JsonResponse(
        {
            "ok": True,
            "duplicate": True,
            "payment": {
                "number": first["number"],
                "amount": money(first["amount"]),
                "date": first["date"].isoformat(),
            },
        }
    )
