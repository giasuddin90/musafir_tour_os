"""T061: webhooks — handshake, signature, idempotency, STOP, ingest."""

import pytest

from core.models import Notification
from crm.models import AssignmentRule, Lead
from customers.models import Consent, Customer
from messaging.models import InboundEvent, Interaction
from messaging.tests.conftest import load

pytestmark = pytest.mark.django_db


def test_handshake(client, wa_account, meta_env):
    url = f"/webhooks/whatsapp/{wa_account.pk}/"
    ok = client.get(
        url, {"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "42"}
    )
    assert ok.status_code == 200 and ok.content == b"42"
    assert (
        client.get(
            url, {"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "42"}
        ).status_code
        == 403
    )


def test_bad_signature_stores_nothing(post_webhook, wa_account):
    response = post_webhook(wa_account, load("whatsapp_text"), secret="wrong")
    assert response.status_code == 403
    assert not InboundEvent.objects.exists()


def test_message_creates_customer_lead_and_conversation(post_webhook, wa_account, make_user):
    owner = make_user()
    rule = AssignmentRule.objects.create(name="All", priority=1, strategy="FIXED_USER")
    rule.pool.set([owner])
    assert post_webhook(wa_account, load("whatsapp_text")).status_code == 200
    lead = Lead.objects.get()
    assert lead.source_id == "WHATSAPP" and lead.owner == owner and lead.service == "HAJJ_UMRAH"
    customer = Customer.objects.get()
    assert customer.primary_phone == "+8801711000001" and customer.whatsapp_id == "8801711000001"
    message = Interaction.objects.get()
    assert (
        message.body == "Umrah package for 2 in March" and message.conversation.customer == customer
    )
    assert Notification.objects.filter(user=owner, kind="NEW_MESSAGE").count() == 1


def test_retry_is_idempotent(post_webhook, wa_account, make_user):
    payload = load("whatsapp_text")
    post_webhook(wa_account, payload)
    post_webhook(wa_account, payload)
    assert Lead.objects.count() == 1 and Interaction.objects.count() == 1
    assert InboundEvent.objects.count() == 1


def test_stop_withdraws_consent_without_lead(post_webhook, wa_account):
    payload = load("whatsapp_text")
    payload["entry"][0]["changes"][0]["value"]["messages"][0]["text"]["body"] = "STOP"
    post_webhook(wa_account, payload)
    assert not Lead.objects.exists()
    assert Consent.objects.get().status == "WITHDRAWN"
    assert Interaction.objects.count() == 1


def test_known_customer_is_linked(post_webhook, wa_account, branch):
    from customers.tests.factories import CustomerFactory

    existing = CustomerFactory(primary_phone="01711000001", branch=branch)
    post_webhook(wa_account, load("whatsapp_text"))
    assert Lead.objects.get().customer == existing
    assert Customer.objects.count() == 1


def test_status_callback(post_webhook, wa_account, make_user):
    from messaging.tests.factories import ConversationFactory, InteractionFactory

    conversation = ConversationFactory(channel_account=wa_account)
    reply = InteractionFactory(
        conversation=conversation,
        direction="OUTBOUND",
        provider_message_id="wamid.OUT1",
        delivery_status="SENT",
    )
    post_webhook(wa_account, load("whatsapp_status", MSGID="wamid.OUT1", STATUS="delivered"))
    reply.refresh_from_db()
    assert reply.delivery_status == "DELIVERED"


def test_stuck_pending_events_are_requeued(wa_account, time_machine):
    import datetime as dt

    from django.utils import timezone

    from messaging.services import requeue_stuck_inbound_events
    from messaging.tests.conftest import load
    from messaging.providers import get_inbound

    time_machine.move_to(timezone.now())
    [event] = get_inbound("WHATSAPP").split_events(load("whatsapp_text"))
    stored = InboundEvent.objects.create(
        channel_account=wa_account,
        kind=event.kind,
        provider_event_id=event.provider_event_id,
        raw_payload=event.payload,
    )
    assert requeue_stuck_inbound_events() == 0
    time_machine.move_to(timezone.now() + dt.timedelta(minutes=3))
    assert requeue_stuck_inbound_events() == 1
    stored.refresh_from_db()
    assert stored.status == "PROCESSED" and Lead.objects.count() == 1
