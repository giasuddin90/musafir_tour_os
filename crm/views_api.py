"""CRM JSON endpoints (contracts/ajax.md CRM)."""

from __future__ import annotations

import json
from typing import Any

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_POST

from core.exceptions import DomainError
from core.mixins import json_error
from crm import services
from crm.models import Lead, LossReason


def _body(request: HttpRequest) -> dict[str, Any]:
    if request.content_type == "application/json":
        try:
            data: dict[str, Any] = json.loads(request.body or b"{}")
            return data
        except json.JSONDecodeError:
            return {}
    return request.POST.dict()


@login_required
@require_POST
def lead_move(request: HttpRequest, pk: Any) -> JsonResponse:
    """POST `/leads/<uuid>/move/` (drag-and-drop and keyboard menu)."""
    if not request.user.has_perm("crm.change_lead"):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    lead = Lead.objects.visible_to(request.user).filter(pk=pk).first()
    if lead is None:
        return json_error("NOT_FOUND", "Lead not found.", 404)
    data = _body(request)
    reason = None
    if data.get("loss_reason_id"):
        reason = LossReason.objects.filter(pk=data["loss_reason_id"], is_active=True).first()
    try:
        lead = services.move_stage(
            lead,
            str(data.get("to_stage", "")),
            request.user,
            reason,
            str(data.get("loss_note", "")),
        )
    except DomainError as err:
        return JsonResponse({"ok": False, **err.as_dict()}, status=err.status_code)
    return JsonResponse(
        {
            "ok": True,
            "lead": {
                "id": str(lead.pk),
                "stage": lead.stage,
                "stage_label": lead.get_stage_display(),
                "closed_at": lead.closed_at.isoformat() if lead.closed_at else None,
            },
        }
    )


@login_required
@require_POST
def lead_score(request: HttpRequest, pk: Any) -> JsonResponse:
    """POST `/leads/<uuid>/score/`."""
    if not request.user.has_perm("crm.change_lead"):
        return json_error("FORBIDDEN", "Not allowed.", 403)
    lead = Lead.objects.visible_to(request.user).filter(pk=pk).first()
    if lead is None:
        return json_error("NOT_FOUND", "Lead not found.", 404)
    data = _body(request)
    try:
        lead = services.set_score(lead, data.get("score") or None, request.user)
    except DomainError as err:
        return JsonResponse({"ok": False, **err.as_dict()}, status=err.status_code)
    return JsonResponse({"ok": True, "score": lead.score or None})
