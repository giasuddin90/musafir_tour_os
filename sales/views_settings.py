"""Service list settings: the services staff pick on an invoice line."""

import uuid
from typing import Any

from django.contrib import messages
from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views import View

from audit.constants import AuditAction
from audit.services import history_for
from core.exceptions import DomainError
from core.features import is_on
from core.mixins import ModulePermissionRequiredMixin
from core.views_generic import SettingsCreateView, SettingsListView, SettingsUpdateView
from sales import services
from sales.forms import ServiceItemForm
from sales.models import ServiceItem


class ServiceListView(SettingsListView):
    """The service list: count cards, name/vendor/status filters and a row per service."""

    model = ServiceItem
    permission_required = "sales.view_serviceitem"
    template_name = "sales/settings/service_list.html"
    title = _("Service list")
    create_url_name = "sales:service-new"
    create_perm = "sales.add_serviceitem"
    edit_url_name = "sales:service-detail"  # each row opens the service page
    search_fields = ("name",)
    STATUSES = {"active": True, "inactive": False}

    def _status(self) -> str:
        """The `?status=` filter, or "" when missing or unknown."""
        status = self.request.GET.get("status", "")
        return status if status in self.STATUSES else ""

    def _vendor(self) -> str:
        """The `?vendor=` filter (a vendor id), or "" when it is not a valid id."""
        try:
            return str(uuid.UUID(self.request.GET.get("vendor", "")))
        except ValueError:
            return ""

    def get_queryset(self) -> Any:
        """Services with their vendor, filtered by name, default vendor and status."""
        qs = super().get_queryset().select_related("default_vendor")
        if self._vendor():
            qs = qs.filter(default_vendor_id=self._vendor())
        if self._status():
            qs = qs.filter(is_active=self.STATUSES[self._status()])
        return qs

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Add the counts (before filters: the cards are the filter), the vendor choices and
        whether any filter is on."""
        ctx = super().get_context_data(**kwargs)
        g = self.request.GET
        ctx["counts"] = ServiceItem.objects.aggregate(
            total=Count("pk"),
            active=Count("pk", filter=Q(is_active=True)),
            inactive=Count("pk", filter=Q(is_active=False)),
        )
        # Only vendors that are some service's default: the others would match nothing.
        ctx["vendors"] = (
            ServiceItem.objects.filter(default_vendor__isnull=False)
            .values_list("default_vendor_id", "default_vendor__name")
            .distinct()
            .order_by("default_vendor__name")
        )
        ctx["status"] = self._status()
        ctx["vendor"] = self._vendor()
        ctx["filtered"] = bool(g.get("q", "").strip() or self._vendor() or self._status())
        return ctx


class _ServiceFormMixin:
    """The service form: sections with their own hints instead of the generic settings form."""

    model = ServiceItem
    form_class = ServiceItemForm
    template_name = "sales/settings/service_form.html"
    list_url_name = "sales:service-list"

    def get_success_url(self) -> str:
        """The saved service's page."""
        return reverse("sales:service-detail", args=[self.object.pk])  # type: ignore[attr-defined]


class ServiceCreateView(_ServiceFormMixin, SettingsCreateView):
    """Add a service."""

    permission_required = "sales.add_serviceitem"
    title = _("New service")
    submit_label = _("Add service")


class ServiceUpdateView(_ServiceFormMixin, SettingsUpdateView):
    """Edit a service."""

    permission_required = "sales.change_serviceitem"
    title = _("Edit service")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Back to the service page, not the list; the title stays short."""
        ctx = super().get_context_data(**kwargs)
        ctx["title"] = self.title
        ctx["back_url"] = reverse("sales:service-detail", args=[self.object.pk])
        ctx["can_delete"] = services.can_delete_service(self.object)
        return ctx


class ServiceDeleteView(ModulePermissionRequiredMixin, View):
    """Soft-delete a service no invoice uses (POST only); the edit page asks first."""

    permission_required = "sales.delete_serviceitem"
    http_method_names = ["post"]

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Delete, or explain why it can't be."""
        item = get_object_or_404(ServiceItem, pk=pk)
        try:
            services.delete_service(item, request.user)
        except DomainError as err:
            messages.error(request, err.message)
            return redirect("sales:service-edit", pk=item.pk)
        messages.success(request, _("Service deleted."))
        return redirect("sales:service-list")


class ServiceDetailView(ModulePermissionRequiredMixin, View):
    """One service: its defaults, what it has sold (for staff who see invoices) and its history."""

    permission_required = "sales.view_serviceitem"

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Service page."""
        item = get_object_or_404(ServiceItem.objects.select_related("default_vendor"), pk=pk)
        show_sales = request.user.has_perm("sales.view_invoice") and is_on("sales:invoice-list")
        context = {
            "item": item,
            "sales": services.service_sales(item, request.user) if show_sales else None,
            "vendor_page": request.user.has_perms(("vendors.view_vendor", "sales.view_cost_price"))
            and is_on("vendors:list"),
            "history": _history(item),
        }
        return render(request, "sales/settings/service_detail.html", context)


HISTORY_TITLES: dict[str, Any] = {
    AuditAction.CREATE: _("Added"),
    AuditAction.UPDATE: _("Edited"),
    AuditAction.DELETE: _("Deleted"),
}


def _history(item: ServiceItem) -> list[dict[str, Any]]:
    """Audit entries of a service, newest first, each naming the fields that changed."""
    labels = {f.name: f.verbose_name for f in ServiceItem._meta.get_fields() if f.concrete}
    entries = []
    for entry in history_for(item)[:20]:
        changed = [str(labels[name]).capitalize() for name in entry.changes or {} if name in labels]
        entries.append(
            {
                "at": entry.created_at,
                "title": HISTORY_TITLES.get(entry.action, entry.get_action_display()),
                "text": ", ".join(changed) if entry.action == AuditAction.UPDATE else "",
                "user": entry.actor,
            }
        )
    return entries
