"""Channel account settings (env prefix only; secrets stay in the environment)."""

from django.utils.translation import gettext_lazy as _

from core.views_generic import SettingsCreateView, SettingsListView, SettingsUpdateView
from messaging.forms import ChannelAccountForm
from messaging.models import ChannelAccount


class ChannelListView(SettingsListView):
    """Connected WhatsApp numbers and Messenger pages."""

    model = ChannelAccount
    permission_required = "messaging.view_channelaccount"
    title = _("Channels")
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


class ChannelCreateView(SettingsCreateView):
    """Connect a channel."""

    model = ChannelAccount
    form_class = ChannelAccountForm
    permission_required = "messaging.add_channelaccount"
    title = _("New channel account")
    list_url_name = "messaging:channel-list"


class ChannelUpdateView(SettingsUpdateView):
    """Edit a channel account."""

    model = ChannelAccount
    form_class = ChannelAccountForm
    permission_required = "messaging.change_channelaccount"
    title = _("Channel account")
    list_url_name = "messaging:channel-list"
