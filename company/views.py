"""Company settings screens (contracts/routes.md Settings)."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views import View

from company.constants import ALLOWED_PLACEHOLDERS, TemplateKey
from company.forms import BranchForm, CompanyProfileForm, MessageTemplateForm, PreferencesForm
from company.models import Branch, CompanyProfile, CompanySettings, MessageTemplate
from company.services import clear_settings_cache
from core.mixins import ModulePermissionRequiredMixin
from core.views_generic import SettingsCreateView, SettingsListView, SettingsUpdateView


class _SingletonView(ModulePermissionRequiredMixin, View):
    form_class: Any = None
    model: Any = None
    title: Any = ""
    template_name = "includes/settings_form.html"
    fields_template = ""

    def _render(self, request: HttpRequest, form: Any) -> HttpResponse:
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "title": self.title,
                "back_url": request.path,
                "fields_template": self.fields_template,
            },
        )

    def get(self, request: HttpRequest) -> HttpResponse:
        """Show the form."""
        return self._render(request, self.form_class(instance=self.model.load()))

    def post(self, request: HttpRequest) -> HttpResponse:
        """Save."""
        form = self.form_class(request.POST, request.FILES, instance=self.model.load())
        if form.is_valid():
            form.save()
            clear_settings_cache()
            messages.success(request, _("Saved."))
            return redirect(request.path)
        return self._render(request, form)


class CompanyProfileView(_SingletonView):
    """Company profile, logo and licences."""

    permission_required = "company.change_companyprofile"
    form_class = CompanyProfileForm
    model = CompanyProfile
    title = gettext_lazy("Company profile")
    fields_template = "company/settings/_profile_fields.html"


class PreferencesView(_SingletonView):
    """VAT, SLA and alert windows."""

    permission_required = "company.change_companysettings"
    form_class = PreferencesForm
    model = CompanySettings
    title = gettext_lazy("Preferences")
    fields_template = "company/settings/_preferences_fields.html"


class BranchListView(SettingsListView):
    """Branches."""

    model = Branch
    permission_required = "company.view_branch"
    title = gettext_lazy("Branches")
    intro = gettext_lazy(
        "Each branch prints its own address on documents and numbers its invoices and receipts "
        "with its code."
    )
    create_label = gettext_lazy("Add branch")
    empty_text = gettext_lazy("No branches yet. Add the head office first.")
    empty_icon = "geo-alt"
    rows_template = "company/settings/_branch_rows.html"
    columns = [
        (gettext_lazy("Name"), "name"),
        (gettext_lazy("Code"), "code"),
        (gettext_lazy("Phone"), "phone"),
        (gettext_lazy("Active"), "is_active"),
    ]
    create_url_name = "company:branch-new"
    create_perm = "company.add_branch"
    edit_url_name = "company:branch-edit"


class BranchCreateView(SettingsCreateView):
    """Add a branch."""

    model = Branch
    form_class = BranchForm
    permission_required = "company.add_branch"
    title = gettext_lazy("New branch")
    list_url_name = "company:branch-list"
    fields_template = "company/settings/_branch_fields.html"


class BranchUpdateView(SettingsUpdateView):
    """Edit a branch."""

    model = Branch
    form_class = BranchForm
    permission_required = "company.change_branch"
    title = gettext_lazy("Branch")
    list_url_name = "company:branch-list"
    fields_template = "company/settings/_branch_fields.html"


class TemplateListView(SettingsListView):
    """Message templates."""

    model = MessageTemplate
    permission_required = "company.view_messagetemplate"
    title = gettext_lazy("Message templates")
    intro = gettext_lazy(
        "The wording sent to customers for invoices, receipts, greetings and updates, one per "
        "purpose and channel."
    )
    create_label = gettext_lazy("Add template")
    empty_text = gettext_lazy("No message templates yet. Add one for invoices first.")
    empty_icon = "chat-square-text"
    rows_template = "company/settings/_template_rows.html"
    columns = [
        (gettext_lazy("Purpose"), "get_key_display"),
        (gettext_lazy("Channel"), "get_channel_display"),
        (gettext_lazy("WhatsApp template"), "whatsapp_template_name"),
        (gettext_lazy("Active"), "is_active"),
    ]
    create_url_name = "company:template-new"
    create_perm = "company.add_messagetemplate"
    edit_url_name = "company:template-edit"


class _TemplateHelp:
    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """List allowed placeholders per purpose."""
        ctx: dict[str, Any] = super().get_context_data(**kwargs)  # type: ignore[misc]
        ctx["help_rows"] = sorted(
            (str(TemplateKey(k).label), ["{" + p + "}" for p in sorted(v)])
            for k, v in ALLOWED_PLACEHOLDERS.items()
        )
        ctx["help_template"] = "company/template_help.html"
        return ctx


class TemplateCreateView(_TemplateHelp, SettingsCreateView):
    """Add a template."""

    model = MessageTemplate
    form_class = MessageTemplateForm
    permission_required = "company.add_messagetemplate"
    title = gettext_lazy("New message template")
    list_url_name = "company:template-list"


class TemplateUpdateView(_TemplateHelp, SettingsUpdateView):
    """Edit a template."""

    model = MessageTemplate
    form_class = MessageTemplateForm
    permission_required = "company.change_messagetemplate"
    title = gettext_lazy("Message template")
    list_url_name = "company:template-list"
