"""T022: outbound sending rules (contracts/providers.md)."""

import datetime as dt

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from company.tests.factories import MessageTemplateFactory
from core.models import Notification
from customers.services import record_consent
from customers.tests.factories import CustomerFactory
from messaging.models import Interaction, OutboundMessage
from messaging.providers.base import SendResult
from messaging.services import send_to_customer
from messaging.tests.factories import ChannelAccountFactory, InteractionFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def templates():
    MessageTemplateFactory(
        key="BIRTHDAY", channel="WHATSAPP", body="Happy birthday, {customer_name}!"
    )
    MessageTemplateFactory(key="BIRTHDAY", channel="SMS", body="Happy birthday, {customer_name}!")


@pytest.fixture
def customer(make_user):
    ChannelAccountFactory()
    return CustomerFactory(
        owner=make_user(), whatsapp_id="8801711000000", primary_phone="01711000000"
    )


@pytest.fixture
def run(django_capture_on_commit_callbacks):
    def _run(customer, **kw):
        with django_capture_on_commit_callbacks(execute=True):
            outbound = send_to_customer(
                customer, "BIRTHDAY", {"customer_name": customer.name}, purpose="GREETING", **kw
            )
        outbound.refresh_from_db()
        return outbound

    return _run


def test_no_consent_skips(templates, customer, run):
    assert run(customer).status == "SKIPPED_NO_CONSENT"


def test_outside_window_uses_template(templates, customer, run):
    record_consent(customer, "WHATSAPP", "GRANTED", "FORM")
    outbound = run(customer)
    assert outbound.status == "SENT"
    assert outbound.template.whatsapp_template_name == "greeting_v1"
    assert outbound.template_params == [customer.name]


def test_inside_window_sends_free_text(templates, customer, run):
    record_consent(customer, "WHATSAPP", "GRANTED", "FORM")
    InteractionFactory(
        conversation__customer=customer, occurred_at=timezone.now() - dt.timedelta(hours=2)
    )
    outbound = run(customer)
    assert outbound.status == "SENT"
    assert outbound.template is None


def test_no_whatsapp_template_falls_back_to_sms(customer, django_capture_on_commit_callbacks):
    MessageTemplateFactory(key="BIRTHDAY", channel="SMS", body="HB {customer_name}")
    record_consent(customer, "WHATSAPP", "GRANTED", "FORM")
    record_consent(customer, "SMS", "GRANTED", "FORM")
    with django_capture_on_commit_callbacks(execute=True):
        send_to_customer(customer, "BIRTHDAY", {"customer_name": "R"}, purpose="GREETING")
    statuses = set(OutboundMessage.objects.values_list("channel", "status"))
    assert ("WHATSAPP", "SKIPPED_OUTSIDE_WINDOW") in statuses
    assert ("SMS", "SENT") in statuses


def test_retries_five_times_then_fails_and_notifies(templates, customer, monkeypatch, run):
    record_consent(customer, "WHATSAPP", "GRANTED", "FORM")
    calls = {"n": 0}

    def failing(self, account, recipient, name, params):
        calls["n"] += 1
        return SendResult(
            ok=False, error_code="131000", error_message="Server error", retryable=True
        )

    monkeypatch.setattr("messaging.providers.console.ConsoleChannel.send_template", failing)
    outbound = run(customer)
    assert calls["n"] == 5
    assert outbound.status == "FAILED"
    assert outbound.attempts == 5
    assert Interaction.objects.filter(customer=customer, channel="SYSTEM").exists()
    assert Notification.objects.filter(user=customer.owner, kind="MESSAGE_FAILED").exists()
    assert OutboundMessage.objects.filter(fallback_of=outbound, channel="SMS").exists()


def test_once_per_occasion(templates, customer, run):
    record_consent(customer, "WHATSAPP", "GRANTED", "FORM")
    occasion = timezone.now().replace(hour=9, minute=0, second=0, microsecond=0)
    run(customer, scheduled_for=occasion)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            send_to_customer(
                customer,
                "BIRTHDAY",
                {"customer_name": "x"},
                purpose="GREETING",
                scheduled_for=occasion,
            )
