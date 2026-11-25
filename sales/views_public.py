"""Signed share pages `/s/i/`, `/s/r/`, `/s/n/` (research R19). Private: noindex + no-store."""

from __future__ import annotations

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from sales.services import resolve_share_token
from sales.views import print_context


def _private(response: HttpResponse) -> HttpResponse:
    response["Cache-Control"] = "private, no-store"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response


@require_GET
def shared_invoice(request: HttpRequest, token: str) -> HttpResponse:
    """Read-only invoice for the customer (no vendor, cost, owner or internal notes)."""
    invoice = resolve_share_token("i", token)
    if invoice is None or invoice.state == "DRAFT":
        raise Http404
    return _private(
        render(request, "sales/public/invoice.html", {**print_context(invoice), "public": True})
    )


@require_GET
def shared_receipt(request: HttpRequest, token: str) -> HttpResponse:
    """Read-only receipt."""
    payment = resolve_share_token("r", token)
    if payment is None:
        raise Http404
    return _private(
        render(
            request,
            "sales/public/receipt.html",
            {
                "payment": payment,
                "branch": payment.branch,
                "allocations": payment.allocations.select_related("invoice"),
                "public": True,
            },
        )
    )


@require_GET
def shared_refund_note(request: HttpRequest, token: str) -> HttpResponse:
    """Read-only refund note."""
    payout = resolve_share_token("n", token)
    if payout is None:
        raise Http404
    return _private(
        render(
            request,
            "sales/public/refund_note.html",
            {"payout": payout, "branch": payout.customer.branch, "public": True},
        )
    )
