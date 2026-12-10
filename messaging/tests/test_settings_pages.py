"""Channel settings pages: rows with the webhook path, form sections and the env-name help."""

import pytest

from messaging.models import ChannelAccount

pytestmark = pytest.mark.django_db


def test_channel_list_rows(client, superadmin, branch):
    wa = ChannelAccount.objects.create(
        channel="WHATSAPP",
        display_name="Main WhatsApp",
        external_id="109876543210",
        branch=branch,
        env_prefix="WA_MAIN",
    )
    ChannelAccount.objects.create(
        channel="SMS", display_name="SMS gateway", env_prefix="SMS_MAIN", is_active=False
    )
    client.force_login(superadmin)
    response = client.get("/settings/channels/")
    assert "messaging/settings/_channel_rows.html" in [t.name for t in response.templates]
    html = response.content.decode()
    assert "bi-whatsapp" in html
    assert '<span class="mono">WA_MAIN</span>' in html
    assert '<span class="mono">109876543210</span>' in html
    assert f"/webhooks/whatsapp/{wa.pk}/" in html
    assert "First branch" in html
    assert "Add channel" in html
    assert "Secrets stay in the server environment" in html


def test_channel_form_sections_and_env_names(client, superadmin):
    wa = ChannelAccount.objects.create(
        channel="WHATSAPP", display_name="Main WhatsApp", env_prefix="WA_MAIN"
    )
    client.force_login(superadmin)
    response = client.get(f"/settings/channels/{wa.pk}/")
    names = [t.name for t in response.templates]
    assert "messaging/settings/_channel_fields.html" in names
    assert "messaging/settings/_channel_help.html" in names
    form = response.context["form"]
    assert form.fields["env_prefix"].label == "Environment prefix"
    assert form.fields["is_active"].label == "Active"
    html = response.content.decode()
    for heading in ("Channel", "Connection"):
        assert f">{heading}</h2>" in html
    assert "<code>WA_MAIN_ACCESS_TOKEN</code>" in html
    assert f"/webhooks/whatsapp/{wa.pk}/" in html


def test_new_channel_form_uses_a_placeholder_prefix(client, superadmin):
    client.force_login(superadmin)
    html = client.get("/settings/channels/new/").content.decode()
    assert "<code>PREFIX_ACCESS_TOKEN</code>" in html
    assert "Add channel" in html


@pytest.mark.parametrize(
    "channel,path", [("WHATSAPP", "whatsapp"), ("MESSENGER", "messenger"), ("SMS", "")]
)
def test_webhook_path(channel, path):
    account = ChannelAccount.objects.create(channel=channel, display_name="X", env_prefix="X")
    expected = f"/webhooks/{path}/{account.pk}/" if path else ""
    assert account.webhook_path() == expected


def test_unsaved_channel_has_no_webhook_path():
    assert ChannelAccount(channel="WHATSAPP").webhook_path() == ""
