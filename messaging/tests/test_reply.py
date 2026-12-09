"""T063: reply_in_conversation and friends."""

import datetime as dt

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from company.tests.factories import MessageTemplateFactory
from core.constants import DataLevel, Module
from core.exceptions import DomainError
from crm.models import Lead
from customers.services import record_consent
from messaging import services
from messaging.models import Interaction
from messaging.providers.base import SendResult
from messaging.tests.factories import ChannelAccountFactory, ConversationFactory, InteractionFactory

pytestmark = pytest.mark.django_db
PDF = b"%PDF-1.4 test"


@pytest.fixture
def agent(make_user):
    return make_user(
        perms=[
            "messaging.view_conversation",
            "messaging.add_interaction",
            "messaging.view_unassigned_conversation",
        ],
        levels={Module.CRM: DataLevel.OWN},
    )


@pytest.fixture
def conversation(agent, branch):
    conv = ConversationFactory(
        channel_account=ChannelAccountFactory(channel="WHATSAPP"),
        branch=branch,
        customer__owner=agent,
        customer__branch=branch,
    )
    InteractionFactory(conversation=conv, occurred_at=timezone.now() - dt.timedelta(hours=1))
    return conv


@pytest.fixture
def send(django_capture_on_commit_callbacks):
    def _send(*args, **kwargs):
        with django_capture_on_commit_callbacks(execute=True):
            interaction = services.reply_in_conversation(*args, **kwargs)
        interaction.refresh_from_db()
        return interaction

    return _send


def test_text_inside_window_is_sent(conversation, agent, send):
    reply = send(conversation, agent, text="Assalamu alaikum")
    assert reply.delivery_status == "SENT" and reply.provider_message_id.startswith("console-")
    assert reply.author == agent


def test_pdf_reply(conversation, agent, send):
    reply = send(conversation, agent, file=SimpleUploadedFile("invoice.pdf", PDF))
    assert reply.message_type == "DOCUMENT"
    assert reply.attachments.get().file.name.startswith("messages/")


def test_window_closed(conversation, agent, time_machine):
    time_machine.move_to(timezone.now() + dt.timedelta(hours=25))
    with pytest.raises(DomainError) as err:
        services.reply_in_conversation(conversation, agent, text="hi")
    assert err.value.code == "REPLY_WINDOW_CLOSED"


def test_template_outside_window_on_whatsapp(conversation, agent, send, time_machine):
    MessageTemplateFactory(
        key="FOLLOW_UP", channel="WHATSAPP", body="Hello {customer_name}, this is {staff_name}"
    )
    time_machine.move_to(timezone.now() + dt.timedelta(hours=25))
    reply = send(conversation, agent, template_key="FOLLOW_UP", template_params=["Rahim", "Karim"])
    assert reply.message_type == "TEMPLATE" and reply.delivery_status == "SENT"
    assert reply.outbound.template_params == ["Rahim", "Karim"]


def test_messenger_template_unsupported(agent, branch):
    conv = ConversationFactory(
        channel_account=ChannelAccountFactory(channel="MESSENGER"),
        customer__owner=agent,
        branch=branch,
    )
    with pytest.raises(DomainError) as err:
        services.reply_in_conversation(conv, agent, template_key="FOLLOW_UP")
    assert err.value.code == "TEMPLATE_UNSUPPORTED"


def test_stop_blocks_templates(conversation, agent):
    MessageTemplateFactory(key="FOLLOW_UP", channel="WHATSAPP", body="Hello {customer_name}")
    record_consent(conversation.customer, "WHATSAPP", "WITHDRAWN", "STOP_KEYWORD")
    with pytest.raises(DomainError) as err:
        services.reply_in_conversation(conversation, agent, template_key="FOLLOW_UP")
    assert err.value.code == "CONSENT_WITHDRAWN"


def test_empty_and_invalid_file(conversation, agent):
    with pytest.raises(DomainError) as err:
        services.reply_in_conversation(conversation, agent)
    assert err.value.code == "EMPTY_REPLY"
    with pytest.raises(DomainError) as err:
        services.reply_in_conversation(
            conversation, agent, file=SimpleUploadedFile("x.exe", b"MZ" * 10)
        )
    assert err.value.code == "FILE_INVALID"


def test_retries_then_fails_then_retry(
    conversation, agent, send, monkeypatch, django_capture_on_commit_callbacks
):
    calls = {"n": 0}

    def failing(self, account, recipient, text):
        calls["n"] += 1
        return SendResult(ok=False, error_code="131000", error_message="boom", retryable=True)

    monkeypatch.setattr("messaging.providers.console.ConsoleChannel.send_text", failing)
    reply = send(conversation, agent, text="hi")
    assert calls["n"] == 5 and reply.delivery_status == "FAILED"
    monkeypatch.undo()
    with django_capture_on_commit_callbacks(execute=True):
        services.retry_reply(reply, agent)
    reply.refresh_from_db()
    assert reply.delivery_status == "SENT"
    with pytest.raises(DomainError) as err:
        services.retry_reply(reply, agent)
    assert err.value.code == "NOT_FAILED"


def test_reply_sets_first_response(conversation, agent, send):
    lead = Lead.objects.create(
        customer=conversation.customer,
        source_id="WHATSAPP",
        service="VISA",
        owner=agent,
        branch=conversation.branch,
    )
    send(conversation, agent, text="hello")
    lead.refresh_from_db()
    assert lead.first_response_at is not None


def test_reply_to_unassigned_takes_it(agent, branch, send):
    conv = ConversationFactory(
        channel_account=ChannelAccountFactory(), customer__owner=None, branch=branch
    )
    InteractionFactory(conversation=conv)
    lead = Lead.objects.create(
        customer=conv.customer, source_id="WHATSAPP", service="VISA", branch=branch
    )
    send(conv, agent, text="hello")
    lead.refresh_from_db()
    assert lead.owner == agent


def test_take_race(make_user, branch):
    from crm.services import take_conversation

    a = make_user(perms=["messaging.view_unassigned_conversation"])
    b = make_user(perms=["messaging.view_unassigned_conversation"])
    conv = ConversationFactory(
        channel_account=ChannelAccountFactory(), customer__owner=None, branch=branch
    )
    Lead.objects.create(customer=conv.customer, source_id="WHATSAPP", service="VISA", branch=branch)
    take_conversation(conv, a)
    with pytest.raises(DomainError) as err:
        take_conversation(conv, b)
    assert err.value.code == "ALREADY_ASSIGNED"


def test_internal_note_and_locked_messages(conversation, agent):
    note = services.add_note(conversation, agent, "Customer prefers evening calls")
    assert note.direction == "INTERNAL" and not hasattr(note, "outbound_set")
    with pytest.raises(DomainError):
        services.refuse_channel_message_change(
            Interaction.objects.filter(conversation=conversation, channel="WHATSAPP").first()
        )
