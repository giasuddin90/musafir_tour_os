"""Channel account settings (env prefix only; secrets stay in the environment)."""

from typing import Any

from django.utils.translation import gettext_lazy as _

from core.views_generic import SettingsCreateView, SettingsListView, SettingsUpdateView
from messaging.forms import ChannelAccountForm
from messaging.models import ChannelAccount


class ChannelListView(SettingsListView):
    """Connected WhatsApp numbers and Messenger pages."""

    model = ChannelAccount
    permission_required = "messaging.view_channelaccount"
    rows_template = "messaging/settings/_channel_rows.html"
    title = _("Channels")
    intro = _(
        "The WhatsApp numbers and Messenger pages the inbox listens to. Secrets stay in the "
        "server environment, never here."
    )
    create_label = _("Add channel")
    empty_text = _("No channels yet. Add your WhatsApp number to start receiving chats.")
    empty_icon = "broadcast"
    columns = [
        (_("Name"), "display_name"),
        (_("Channel"), "get_channel_display"),
        (_("External id"), "external_id"),
        (_("Env prefix"), "env_prefix"),
        (_("Webhook id"), "pk"),
        (_("Active"), "is_active"),
    ]
    create_url_name = "messaging:channel-new"
    create_perm = "messaging.add_channelaccount"
    edit_url_name = "messaging:channel-edit"

    def get_queryset(self) -> Any:
        """With branch names."""
        return super().get_queryset().select_related("branch")


class _ChannelForm:
    """Shared wording of the channel forms."""

    model = ChannelAccount
    form_class = ChannelAccountForm
    fields_template = "messaging/settings/_channel_fields.html"
    help_template = "messaging/settings/_channel_help.html"
    list_url_name = "messaging:channel-list"


class ChannelCreateView(_ChannelForm, SettingsCreateView):
    """Connect a channel."""

    permission_required = "messaging.add_channelaccount"
    title = _("New channel")
    submit_label = _("Add channel")


class ChannelUpdateView(_ChannelForm, SettingsUpdateView):
    """Edit a channel account."""

    permission_required = "messaging.change_channelaccount"
    title = _("Channel")
