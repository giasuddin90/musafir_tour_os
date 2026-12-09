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
    rows_template = "sales/settings/_service_rows.html"
    intro = _(
        "Services staff pick on an invoice line. A service fills in the line’s description, "
        "price and vendor."
    )
    create_label = _("Add service")
    empty_text = _("No services yet. Add the ones you sell most.")
    empty_icon = "tags"
    search_label = _("Service name")

    def get_queryset(self) -> Any:
        """Services with their vendor, for the list."""
        return super().get_queryset().select_related("default_vendor")


class ServiceCreateView(SettingsCreateView):
    """Add a service."""

    model = ServiceItem
    form_class = ServiceItemForm
    permission_required = "sales.add_serviceitem"
    help_template = "sales/settings/_service_help.html"
    title = _("New service")
    submit_label = _("Add service")
    list_url_name = "sales:service-list"


class ServiceUpdateView(SettingsUpdateView):
    """Edit a service."""

    model = ServiceItem
    form_class = ServiceItemForm
    permission_required = "sales.change_serviceitem"
    help_template = "sales/settings/_service_help.html"
    title = _("Service")
    list_url_name = "sales:service-list"
