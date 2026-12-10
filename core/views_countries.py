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
    rows_template = "core/settings/_country_rows.html"
    title = _("Countries")
    intro = _(
        "Staff pick countries for document checklists and knowledge base articles. The ISO "
        "list comes ready; add a place it lacks or switch off ones you never use."
    )
    create_label = _("Add country")
    empty_text = _("No countries yet. Add the destinations you sell.")
    empty_icon = "globe2"
    search_label = _("Country name or ISO code")
    columns = [(_("Name"), "name"), (_("ISO code"), "code"), (_("Active"), "is_active")]
    create_url_name = "core:country-new"
    create_perm = "core.add_country"
    edit_url_name = "core:country-edit"
    search_fields = ("name", "code")


class _CountryForm:
    """Shared wording of the country forms."""

    model = Country
    form_class = CountryForm
    fields_template = "core/settings/_country_fields.html"
    help_template = "core/settings/_country_help.html"
    list_url_name = "core:country-list"


class CountryCreateView(_CountryForm, SettingsCreateView):
    """New country (for a place the ISO list lacks)."""

    permission_required = "core.add_country"
    title = _("New country")
    submit_label = _("Add country")


class CountryUpdateView(_CountryForm, SettingsUpdateView):
    """Edit country."""

    permission_required = "core.change_country"
    title = _("Country")
