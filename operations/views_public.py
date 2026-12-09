"""Signed voucher page `/s/v/<token>/` for the customer. Private: noindex and no-store."""

from __future__ import annotations

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from operations import services


@require_GET
def shared_voucher(request: HttpRequest, token: str) -> HttpResponse:
    """Read-only voucher (no prices, vendor or identity data)."""
    case = services.resolve_voucher_token(token)
    if case is None:
        raise Http404
    response = render(
        request,
        "operations/public/voucher.html",
        {**services.voucher_context(case), "public": True},
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response
