"""T062: conversation sync."""

import datetime as dt

import pytest

from core.models import Notification
from messaging.models import Conversation, Interaction, MessageAttachment
from messaging.tests.conftest import load
from messaging.tests.factories import ConversationFactory, InteractionFactory

pytestmark = pytest.mark.django_db


def test_one_conversation_per_contact_and_sender_time_order(post_webhook, wa_account):
    post_webhook(wa_account, load("whatsapp_text"))
    late = load("whatsapp_text")
    msg = late["entry"][0]["changes"][0]["value"]["messages"][0]
    msg.update({"id": "wamid.EARLY", "timestamp": "1763999000", "text": {"body": "sent earlier"}})
    post_webhook(wa_account, late)
    assert Conversation.objects.count() == 1
    bodies = list(Interaction.objects.order_by("occurred_at").values_list("body", flat=True))
    assert bodies == ["sent earlier", "Umrah package for 2 in March"]


def test_media_is_downloaded_privately(post_webhook, wa_account, settings):
    post_webhook(wa_account, load("whatsapp_image"))
    attachment = MessageAttachment.objects.get()
    assert attachment.download_status == "DONE"
    assert attachment.file.name.startswith("messages/")
    assert attachment.saved_document is None
    assert Interaction.objects.get().message_type == "IMAGE"


def test_unsupported_type_stored_with_label(post_webhook, wa_account):
    post_webhook(wa_account, load("whatsapp_location"))
    assert Interaction.objects.get().body.startswith("Location shared")


def test_messenger_echo_and_edit(post_webhook, fb_account):
    post_webhook(fb_account, load("messenger_text"))
    post_webhook(fb_account, load("messenger_echo"))
    echo = Interaction.objects.get(provider_message_id="m_ECHO1")
    assert (
        echo.direction == "OUTBOUND"
        and echo.author is None
        and "Sent outside the system" in echo.body
    )
    post_webhook(fb_account, load("messenger_edit"))
    original = Interaction.objects.get(provider_message_id="m_TEXT1")
    assert original.edited_at is not None
    assert (
        original.body.startswith("Hotel in Cox's Bazar")
        and "Edited: Hotel in Sylhet" in original.body
    )


def test_echo_of_dashboard_reply_is_not_duplicated(post_webhook, fb_account):
    post_webhook(fb_account, load("messenger_text"))
    conversation = Conversation.objects.get()
    InteractionFactory(
        conversation=conversation,
        direction="OUTBOUND",
        provider_message_id="m_ECHO1",
        channel="MESSENGER",
    )
    post_webhook(fb_account, load("messenger_echo"))
    assert Interaction.objects.filter(provider_message_id="m_ECHO1").count() == 1


def test_messenger_read_watermark(post_webhook, fb_account):
    post_webhook(fb_account, load("messenger_text"))
    conversation = Conversation.objects.get()
    out = InteractionFactory(
        conversation=conversation,
        channel="MESSENGER",
        direction="OUTBOUND",
        delivery_status="SENT",
        provider_message_id="m_OUT",
        occurred_at=dt.datetime.fromtimestamp(1764000150, tz=dt.UTC),
    )
    post_webhook(fb_account, load("messenger_read"))
    out.refresh_from_db()
    assert out.delivery_status == "READ"


def test_statuses_move_forward_only_and_failure_notifies(post_webhook, wa_account, make_user):
    author = make_user()
    conversation = ConversationFactory(channel_account=wa_account)
    reply = InteractionFactory(
        conversation=conversation,
        direction="OUTBOUND",
        provider_message_id="wamid.X",
        delivery_status="SENT",
        author=author,
    )
    post_webhook(wa_account, load("whatsapp_status", MSGID="wamid.X", STATUS="read"))
    post_webhook(wa_account, load("whatsapp_status", MSGID="wamid.X", STATUS="delivered"))
    reply.refresh_from_db()
    assert reply.delivery_status == "READ"
    other = InteractionFactory(
        conversation=conversation,
        direction="OUTBOUND",
        provider_message_id="wamid.F",
        delivery_status="SENT",
        author=author,
    )
    payload = load("whatsapp_status", MSGID="wamid.F", STATUS="failed")
    payload["entry"][0]["changes"][0]["value"]["statuses"][0]["errors"] = [
        {"code": 131026, "title": "Message undeliverable"}
    ]
    post_webhook(wa_account, payload)
    other.refresh_from_db()
    assert other.delivery_status == "FAILED"
    assert Notification.objects.filter(user=author, kind="MESSAGE_FAILED").exists()
