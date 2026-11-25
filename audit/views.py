"""Audit trail viewer (contracts/routes.md Settings): company-level access only."""

from __future__ import annotations

from typing import Any

from django.utils.dateparse import parse_date
from django.views.generic import ListView

from audit.constants import AuditAction
from audit.models import AuditEntry
from core.constants import DataLevel, Module
from core.mixins import ModulePermissionRequiredMixin
from users.services import data_level


class AuditListView(ModulePermissionRequiredMixin, ListView):
    """Filter by user, object, action and date."""

    permission_required = "audit.view_auditentry"
    template_name = "audit/audit_list.html"
    paginate_by = 50

    def has_permission(self) -> bool:
        """Needs the permission and COMPANY data level on AUDIT."""
        user = self.request.user
        return super().has_permission() and data_level(user, Module.AUDIT) == DataLevel.COMPANY

    def get_queryset(self) -> Any:
        """Filtered entries, newest first."""
        qs = AuditEntry.objects.select_related("actor", "content_type")
        g = self.request.GET
        if g.get("user"):
            qs = qs.filter(actor_id=g["user"])
        if g.get("action"):
            qs = qs.filter(action=g["action"])
        if g.get("object"):
            qs = qs.filter(object_repr__icontains=g["object"])
        if g.get("model"):
            qs = qs.filter(content_type__model=g["model"].lower())
        if g.get("date_from") and parse_date(g["date_from"]):
            qs = qs.filter(created_at__date__gte=parse_date(g["date_from"]))
        if g.get("date_to") and parse_date(g["date_to"]):
            qs = qs.filter(created_at__date__lte=parse_date(g["date_to"]))
        return qs

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Filter choices."""
        from users.models import User

        ctx = super().get_context_data(**kwargs)
        ctx["actions"] = AuditAction.choices
        ctx["users"] = User.objects.order_by("full_name")
        return ctx
