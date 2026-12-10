"""Audit trail viewer (contracts/routes.md Settings): company-level access only."""

from __future__ import annotations

from typing import Any

from django.apps import apps
from django.utils.dateparse import parse_date
from django.utils.translation import gettext as _
from django.views.generic import ListView

from audit.constants import AuditAction
from audit.mixins import AuditedModel
from audit.models import AuditEntry
from core.constants import DataLevel, Module
from core.mixins import ModulePermissionRequiredMixin
from users.services import data_level


def audited_model_choices() -> list[tuple[str, str]]:
    """(model name, readable name) for every audited model, from the code (no table scan)."""
    choices = {
        str(model._meta.model_name): str(model._meta.verbose_name).capitalize()
        for model in apps.get_models()
        if issubclass(model, AuditedModel)
    }
    return sorted(choices.items(), key=lambda item: item[1])


class AuditListView(ModulePermissionRequiredMixin, ListView):
    """Filter by user, record type, record, action and date. Read-only: entries are append-only."""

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

    def _without(self, key: str) -> str:
        """This page's query string minus one filter (and the page number)."""
        params = self.request.GET.copy()
        params.pop(key, None)
        params.pop("page", None)
        return f"?{params.urlencode()}"

    def _filter_labels(self, users: Any, models: list[tuple[str, str]]) -> list[tuple[str, str]]:
        """(label, query parameter) for each filter in use."""
        g = self.request.GET
        labels: list[tuple[str, str]] = []
        if g.get("object"):
            labels.append((f"“{g['object'].strip()}”", "object"))
        if g.get("user"):
            name = next((str(u) for u in users if str(u.pk) == g["user"]), g["user"])
            labels.append((name, "user"))
        if g.get("action"):
            labels.append((str(dict(AuditAction.choices).get(g["action"], g["action"])), "action"))
        if g.get("model"):
            labels.append((dict(models).get(g["model"].lower(), g["model"]), "model"))
        if g.get("date_from"):
            labels.append((_("From %(d)s") % {"d": g["date_from"]}, "date_from"))
        if g.get("date_to"):
            labels.append((_("To %(d)s") % {"d": g["date_to"]}, "date_to"))
        return labels

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Filter choices and the filters in use (as removable chips)."""
        from users.models import User

        ctx = super().get_context_data(**kwargs)
        users = list(User.objects.order_by("full_name"))
        models = audited_model_choices()
        labels = self._filter_labels(users, models)
        ctx.update(
            {
                "actions": AuditAction.choices,
                "users": users,
                "models": models,
                "active_filters": [(label, self._without(key)) for label, key in labels],
                "more_filters": sum(1 for _label, key in labels if key != "object"),
            }
        )
        return ctx
