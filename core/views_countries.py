"""Country settings: the seeded ISO list, which staff can rename, extend or switch off."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from core.forms import CountryForm
from core.models import Country
from core.views_generic import SettingsCreateView, SettingsListView, SettingsUpdateView


class CountryListView(SettingsListView):
    """Countries."""

    model = Country
    permission_required = "core.view_country"
    title = _("Countries")
    columns = [(_("Name"), "name"), (_("ISO code"), "code"), (_("Active"), "is_active")]
    create_url_name = "core:country-new"
    create_perm = "core.add_country"
    edit_url_name = "core:country-edit"
    search_fields = ("name", "code")


class CountryCreateView(SettingsCreateView):
    """New country (for a place the ISO list lacks)."""

    model = Country
    form_class = CountryForm
    permission_required = "core.add_country"
    title = _("New country")
    list_url_name = "core:country-list"


class CountryUpdateView(SettingsUpdateView):
    """Edit country."""

    model = Country
    form_class = CountryForm
    permission_required = "core.change_country"
    title = _("Country")
    list_url_name = "core:country-list"
