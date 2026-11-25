"""T087: passport expiry alerts and greetings."""

import datetime as dt

import pytest
from django.utils import timezone

from company.tests.factories import MessageTemplateFactory
from core.models import Notification
from customers.services import passport_expiry_alerts, record_consent
from customers.tests.factories import CustomerFactory, TravellerFactory
from messaging.greetings import send_occasion_greetings
from messaging.models import OutboundMessage

pytestmark = pytest.mark.django_db


def test_passport_alert_once(make_user):
    owner = make_user()
    today = dt.date(2026, 11, 24)
    soon = TravellerFactory(
        customer=CustomerFactory(owner=owner), passport_expiry_date=dt.date(2027, 3, 1)
    )
    TravellerFactory(
        customer=CustomerFactory(owner=owner), passport_expiry_date=dt.date(2028, 1, 1)
    )
    assert passport_expiry_alerts(today) == 1
    Notification.objects.update(is_read=True)
    assert passport_expiry_alerts(today) == 0
    assert soon.full_name in Notification.objects.get(kind="PASSPORT_EXPIRY").text


def test_greetings_follow_consent_and_send_once(django_capture_on_commit_callbacks, time_machine):
    time_machine.move_to(dt.datetime(2026, 11, 24, 9, 0, tzinfo=timezone.get_current_timezone()))
    MessageTemplateFactory(
        key="BIRTHDAY", channel="WHATSAPP", body="Happy birthday {customer_name}"
    )
    MessageTemplateFactory(key="BIRTHDAY", channel="SMS", body="Happy birthday {customer_name}")
    with_consent = CustomerFactory(date_of_birth=dt.date(1990, 11, 24), whatsapp_id="8801711000001")
    without = CustomerFactory(date_of_birth=dt.date(1985, 11, 24), whatsapp_id="8801711000002")
    CustomerFactory(date_of_birth=dt.date(1985, 11, 25))
    record_consent(with_consent, "WHATSAPP", "GRANTED", "FORM")
    with django_capture_on_commit_callbacks(execute=True):
        assert send_occasion_greetings() == 1
        assert send_occasion_greetings() == 0
    assert OutboundMessage.objects.get(customer=with_consent).status == "SENT"
    assert OutboundMessage.objects.get(customer=without).status == "SKIPPED_NO_CONSENT"
