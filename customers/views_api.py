"""Customer JSON endpoints (contracts/ajax.md Customers)."""

from __future__ import annotations

from typing import Any

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET

from company.services import get_settings
from core.dates import add_months
from core.mixins import json_error
from customers.models import Customer
from customers.services import find_matches
from customers.views import search_customers


@login_required
@require_GET
def customer_search(request: HttpRequest) -> JsonResponse:
    """`/api/customers/search/?q=` — up to 10 customers in scope."""
    if not request.user.has_perm("customers.view_customer"):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    q = request.GET.get("q", "").strip()
    if len(q) < 2:
        return JsonResponse({"ok": True, "results": []})
    qs = search_customers(Customer.objects.visible_to(request.user), q)[:10]
    return JsonResponse(
        {
            "ok": True,
            "results": [
                {
                    "id": str(c.pk),
                    "name": c.name,
                    "phone": c.primary_phone,
                    "type": c.customer_type,
                    "url": f"/customers/{c.pk}/",
                }
                for c in qs
            ],
        }
    )


@login_required
@require_GET
def duplicate_check(request: HttpRequest) -> JsonResponse:
    """`/api/customers/duplicate-check/?phone=&email=&passport=` — matches, names only within scope."""
    if not (
        request.user.has_perm("customers.add_customer") or request.user.has_perm("crm.add_lead")
    ):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    g = request.GET
    result = find_matches(phone=g.get("phone"), email=g.get("email"), passport=g.get("passport"))
    visible = set(
        Customer.objects.visible_to(request.user)
        .filter(pk__in=result.customer_ids)
        .values_list("pk", flat=True)
    )
    matches = []
    for key, ids in result.by_identifier.items():
        for cid in ids:
            customer = Customer.objects.get(pk=cid)
            matches.append(
                {
                    "matched_on": key,
                    "id": str(cid) if cid in visible else None,
                    "name": (
                        customer.name
                        if cid in visible
                        else "Another customer (outside your access)"
                    ),
                    "url": f"/customers/{cid}/" if cid in visible else None,
                }
            )
    return JsonResponse({"ok": True, "conflict": result.conflict, "matches": matches})


@login_required
@require_GET
def customer_travellers(request: HttpRequest, pk: Any) -> JsonResponse:
    """`/api/customers/<uuid>/travellers/` — with a passport warning flag."""
    if not request.user.has_perm("customers.view_customer"):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    customer = Customer.objects.visible_to(request.user).filter(pk=pk).first()
    if customer is None:
        return json_error("NOT_FOUND", "Customer not found.", 404)
    limit = add_months(timezone.localdate(), get_settings().passport_warning_months)
    can_id = request.user.has_perm("customers.view_identity_documents")
    rows = []
    for t in customer.travellers.all():
        passport = (
            t.passport_number
            if can_id
            else (
                "•" * max(len(t.passport_number) - 2, 0) + t.passport_number[-2:]
                if t.passport_number
                else ""
            )
        )
        rows.append(
            {
                "id": t.pk,
                "name": t.full_name,
                "relation": t.relation,
                "passport": passport,
                "passport_expiry": (
                    t.passport_expiry_date.isoformat() if t.passport_expiry_date else None
                ),
                "passport_warning": bool(
                    t.passport_expiry_date and t.passport_expiry_date <= limit
                ),
            }
        )
    return JsonResponse({"ok": True, "travellers": rows})
