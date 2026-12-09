"""CRM settings: assignment rules, loss reasons, lead sources and campaign tags."""

from django.utils.translation import gettext_lazy as _

from core.views_generic import SettingsCreateView, SettingsListView, SettingsUpdateView
from crm.forms import AssignmentRuleForm, CampaignTagForm, LeadSourceForm, LossReasonForm
from crm.models import AssignmentRule, CampaignTag, LeadSource, LossReason


class RuleListView(SettingsListView):
    """Assignment rules in priority order."""

    model = AssignmentRule
    permission_required = "crm.view_assignmentrule"
    title = _("Assignment rules")
    columns = [
        (_("Priority"), "priority"),
        (_("Name"), "name"),
        (_("Service"), "get_service_display"),
        (_("Branch"), "branch"),
        (_("Strategy"), "get_strategy_display"),
        (_("Active"), "is_active"),
    ]
    create_url_name = "crm:rule-new"
    create_perm = "crm.add_assignmentrule"
    edit_url_name = "crm:rule-edit"


class RuleCreateView(SettingsCreateView):
    """Add a rule."""

    model = AssignmentRule
    form_class = AssignmentRuleForm
    permission_required = "crm.add_assignmentrule"
    title = _("New assignment rule")
    list_url_name = "crm:rule-list"


class RuleUpdateView(SettingsUpdateView):
    """Edit a rule."""

    model = AssignmentRule
    form_class = AssignmentRuleForm
    permission_required = "crm.change_assignmentrule"
    title = _("Assignment rule")
    list_url_name = "crm:rule-list"


class LossReasonListView(SettingsListView):
    """Loss reasons."""

    model = LossReason
    permission_required = "crm.view_lossreason"
    title = _("Loss reasons")
    columns = [(_("Order"), "sort_order"), (_("Name"), "name"), (_("Active"), "is_active")]
    create_url_name = "crm:lossreason-new"
    create_perm = "crm.add_lossreason"
    edit_url_name = "crm:lossreason-edit"


class LossReasonCreateView(SettingsCreateView):
    """Add a loss reason."""

    model = LossReason
    form_class = LossReasonForm
    permission_required = "crm.add_lossreason"
    title = _("New loss reason")
    list_url_name = "crm:lossreason-list"


class LossReasonUpdateView(SettingsUpdateView):
    """Edit a loss reason."""

    model = LossReason
    form_class = LossReasonForm
    permission_required = "crm.change_lossreason"
    title = _("Loss reason")
    list_url_name = "crm:lossreason-list"


class LeadSourceListView(SettingsListView):
    """Lead sources (Feature Scope 007)."""

    model = LeadSource
    permission_required = "crm.view_leadsource"
    title = _("Lead sources")
    columns = [
        (_("Order"), "sort_order"),
        (_("Name"), "name"),
        (_("Kind"), "get_kind_display"),
        (_("Active"), "is_active"),
    ]
    search_fields = ("name",)
    create_url_name = "crm:leadsource-new"
    create_perm = "crm.add_leadsource"
    edit_url_name = "crm:leadsource-edit"


class LeadSourceCreateView(SettingsCreateView):
    """Add a lead source."""

    model = LeadSource
    form_class = LeadSourceForm
    permission_required = "crm.add_leadsource"
    title = _("New lead source")
    list_url_name = "crm:leadsource-list"


class LeadSourceUpdateView(SettingsUpdateView):
    """Rename, reorder or switch off a lead source."""

    model = LeadSource
    form_class = LeadSourceForm
    permission_required = "crm.change_leadsource"
    title = _("Lead source")
    list_url_name = "crm:leadsource-list"


class CampaignTagListView(SettingsListView):
    """Campaign tags (Feature Scope 007)."""

    model = CampaignTag
    permission_required = "crm.view_campaigntag"
    title = _("Campaign tags")
    columns = [(_("Order"), "sort_order"), (_("Name"), "name"), (_("Active"), "is_active")]
    search_fields = ("name",)
    create_url_name = "crm:campaigntag-new"
    create_perm = "crm.add_campaigntag"
    edit_url_name = "crm:campaigntag-edit"


class CampaignTagCreateView(SettingsCreateView):
    """Add a campaign tag."""

    model = CampaignTag
    form_class = CampaignTagForm
    permission_required = "crm.add_campaigntag"
    title = _("New campaign tag")
    list_url_name = "crm:campaigntag-list"


class CampaignTagUpdateView(SettingsUpdateView):
    """Edit a campaign tag."""

    model = CampaignTag
    form_class = CampaignTagForm
    permission_required = "crm.change_campaigntag"
    title = _("Campaign tag")
    list_url_name = "crm:campaigntag-list"
