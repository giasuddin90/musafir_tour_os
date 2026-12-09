"""Service list settings (FR-035)."""

from typing import Any

from django.utils.translation import gettext_lazy as _

from core.views_generic import SettingsCreateView, SettingsListView, SettingsUpdateView
from sales.forms import ServiceItemForm
from sales.models import ServiceItem


class ServiceListView(SettingsListView):
    """The service list."""

    model = ServiceItem
    permission_required = "sales.view_serviceitem"
    title = _("Service list")
    columns = [
        (_("Name"), "name"),
        (_("Type"), "get_service_type_display"),
        (_("Default price"), "default_price"),
        (_("Default vendor"), "default_vendor"),
        (_("Active"), "is_active"),
    ]
    create_url_name = "sales:service-new"
    create_perm = "sales.add_serviceitem"
    edit_url_name = "sales:service-edit"
    search_fields = ("name",)
    template_name = "sales/settings/service_list.html"

    def get_queryset(self) -> Any:
        """Services with their vendor, for the list."""
        return super().get_queryset().select_related("default_vendor")


class _ServiceHelpMixin:
    """Adds the panel that explains how a service fills in an invoice line."""

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Context with the help panel."""
        ctx: dict[str, Any] = super().get_context_data(**kwargs)  # type: ignore[misc]
        ctx["help_template"] = "sales/settings/_service_help.html"
        return ctx


class ServiceCreateView(_ServiceHelpMixin, SettingsCreateView):
    """Add a service."""

    model = ServiceItem
    form_class = ServiceItemForm
    permission_required = "sales.add_serviceitem"
    title = _("New service")
    list_url_name = "sales:service-list"


class ServiceUpdateView(_ServiceHelpMixin, SettingsUpdateView):
    """Edit a service."""

    model = ServiceItem
    form_class = ServiceItemForm
    permission_required = "sales.change_serviceitem"
    title = _("Service")
    list_url_name = "sales:service-list"
