"""CRM settings: assignment rules, loss reasons, lead sources and campaign tags."""

from typing import Any

from django.db.models import Count, Q, QuerySet
from django.utils.translation import gettext_lazy as _

from core.views_generic import SettingsCreateView, SettingsListView, SettingsUpdateView
from crm.forms import AssignmentRuleForm, CampaignTagForm, LeadSourceForm, LossReasonForm
from crm.models import AssignmentRule, CampaignTag, LeadSource, LossReason

ORDER_FIELDS = "crm/settings/_order_fields.html"
LEAD_COUNT_ROWS = "crm/settings/_lead_count_rows.html"


def with_lead_count(qs: QuerySet[Any]) -> QuerySet[Any]:
    """Add `lead_count` (deleted leads left out), ordered like the model's Meta.ordering."""
    # Meta.ordering is dropped from GROUP BY queries, so order again.
    return qs.annotate(
        lead_count=Count("leads", filter=Q(leads__deleted_at__isnull=True))
    ).order_by("sort_order", "name")


class RuleListView(SettingsListView):
    """Assignment rules in priority order."""

    model = AssignmentRule
    permission_required = "crm.view_assignmentrule"
    rows_template = "crm/settings/_rule_rows.html"
    title = _("Assignment rules")
    intro = _(
        "Who gets a new lead. Rules are checked from the lowest priority number; the first one "
        "that matches the lead's service and branch picks the owner."
    )
    create_label = _("Add assignment rule")
    empty_text = _("No assignment rules yet. New leads stay unassigned until you add one.")
    empty_icon = "signpost-split"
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

    def get_queryset(self) -> Any:
        """With the branch and the size of each rule's staff pool."""
        return (
            super()
            .get_queryset()
            .select_related("branch")
            .annotate(pool_size=Count("pool"))
            .order_by("priority", "id")
        )


class _RuleForm:
    """Shared wording of the rule forms."""

    model = AssignmentRule
    form_class = AssignmentRuleForm
    fields_template = "crm/settings/_rule_fields.html"
    help_template = "crm/settings/_rule_help.html"
    list_url_name = "crm:rule-list"


class RuleCreateView(_RuleForm, SettingsCreateView):
    """Add a rule."""

    permission_required = "crm.add_assignmentrule"
    title = _("New assignment rule")
    submit_label = _("Add assignment rule")


class RuleUpdateView(_RuleForm, SettingsUpdateView):
    """Edit a rule."""

    permission_required = "crm.change_assignmentrule"
    title = _("Assignment rule")


class LossReasonListView(SettingsListView):
    """Loss reasons."""

    model = LossReason
    permission_required = "crm.view_lossreason"
    rows_template = LEAD_COUNT_ROWS
    title = _("Loss reasons")
    intro = _("Staff pick one when they mark a lead as lost, so you can see why sales slip away.")
    create_label = _("Add loss reason")
    empty_text = _("No loss reasons yet. Add the reasons customers give most, such as price.")
    empty_icon = "x-octagon"
    columns = [(_("Order"), "sort_order"), (_("Name"), "name"), (_("Active"), "is_active")]
    create_url_name = "crm:lossreason-new"
    create_perm = "crm.add_lossreason"
    edit_url_name = "crm:lossreason-edit"

    def get_queryset(self) -> Any:
        """With the number of leads lost for each reason."""
        return with_lead_count(super().get_queryset())


class _LossReasonForm:
    """Shared wording of the loss reason forms."""

    model = LossReason
    form_class = LossReasonForm
    fields_template = ORDER_FIELDS
    help_template = "crm/settings/_loss_reason_help.html"
    list_url_name = "crm:lossreason-list"


class LossReasonCreateView(_LossReasonForm, SettingsCreateView):
    """Add a loss reason."""

    permission_required = "crm.add_lossreason"
    title = _("New loss reason")
    submit_label = _("Add loss reason")


class LossReasonUpdateView(_LossReasonForm, SettingsUpdateView):
    """Edit a loss reason."""

    permission_required = "crm.change_lossreason"
    title = _("Loss reason")


class LeadSourceListView(SettingsListView):
    """Lead sources (Feature Scope 007)."""

    model = LeadSource
    permission_required = "crm.view_leadsource"
    rows_template = "crm/settings/_source_rows.html"
    title = _("Lead sources")
    intro = _(
        "Where a lead came from. WhatsApp and Messenger leads are made by the inbox; staff "
        "pick a source for every other lead."
    )
    create_label = _("Add lead source")
    empty_text = _("No lead sources yet. Add the ways customers reach you, such as a walk-in.")
    empty_icon = "signpost"
    search_label = _("Source name")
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

    def get_queryset(self) -> Any:
        """With the number of leads from each source."""
        return with_lead_count(super().get_queryset())


class _LeadSourceForm:
    """Shared wording of the lead source forms."""

    model = LeadSource
    form_class = LeadSourceForm
    fields_template = ORDER_FIELDS
    help_template = "crm/settings/_source_help.html"
    list_url_name = "crm:leadsource-list"


class LeadSourceCreateView(_LeadSourceForm, SettingsCreateView):
    """Add a lead source."""

    permission_required = "crm.add_leadsource"
    title = _("New lead source")
    submit_label = _("Add lead source")


class LeadSourceUpdateView(_LeadSourceForm, SettingsUpdateView):
    """Rename, reorder or switch off a lead source."""

    permission_required = "crm.change_leadsource"
    title = _("Lead source")


class CampaignTagListView(SettingsListView):
    """Campaign tags (Feature Scope 007)."""

    model = CampaignTag
    permission_required = "crm.view_campaigntag"
    rows_template = LEAD_COUNT_ROWS
    title = _("Campaign tags")
    intro = _("Tag leads with the offer or advert that brought them, to see which ones work.")
    create_label = _("Add campaign tag")
    empty_text = _("No campaign tags yet. Add one for your next offer, such as an Eid package.")
    empty_icon = "megaphone"
    search_label = _("Tag name")
    columns = [(_("Order"), "sort_order"), (_("Name"), "name"), (_("Active"), "is_active")]
    search_fields = ("name",)
    create_url_name = "crm:campaigntag-new"
    create_perm = "crm.add_campaigntag"
    edit_url_name = "crm:campaigntag-edit"

    def get_queryset(self) -> Any:
        """With the number of leads carrying each tag."""
        return with_lead_count(super().get_queryset())


class _CampaignTagForm:
    """Shared wording of the campaign tag forms."""

    model = CampaignTag
    form_class = CampaignTagForm
    fields_template = ORDER_FIELDS
    help_template = "crm/settings/_tag_help.html"
    list_url_name = "crm:campaigntag-list"


class CampaignTagCreateView(_CampaignTagForm, SettingsCreateView):
    """Add a campaign tag."""

    permission_required = "crm.add_campaigntag"
    title = _("New campaign tag")
    submit_label = _("Add campaign tag")


class CampaignTagUpdateView(_CampaignTagForm, SettingsUpdateView):
    """Edit a campaign tag."""

    permission_required = "crm.change_campaigntag"
    title = _("Campaign tag")
