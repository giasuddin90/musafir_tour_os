"""T088: profile, timeline entry and travellers JSON."""

import datetime as dt

import pytest
from django.utils import timezone

from core.constants import DataLevel, Module
from customers.tests.factories import CustomerFactory, TravellerFactory
from messaging.models import Interaction
from messaging.tests.factories import ConversationFactory, InteractionFactory

pytestmark = pytest.mark.django_db
PERMS = [
    "customers.view_customer",
    "customers.change_customer",
    "messaging.add_interaction",
    "messaging.view_conversation",
]


@pytest.fixture
def staff(make_user):
    return make_user(
        perms=PERMS, levels={Module.CUSTOMERS: DataLevel.OWN, Module.CRM: DataLevel.OWN}
    )


def test_profile_timeline_in_date_order(client, staff, branch):
    customer = CustomerFactory(owner=staff, branch=branch)
    conv = ConversationFactory(customer=customer)
    InteractionFactory(
        conversation=conv, body="first message", occurred_at=timezone.now() - dt.timedelta(hours=2)
    )
    Interaction.objects.create(
        customer=customer,
        channel="CALL",
        direction="OUTBOUND",
        body="called back",
        author=staff,
        occurred_at=timezone.now(),
    )
    client.force_login(staff)
    html = client.get(f"/customers/{customer.pk}/").content.decode()
    assert html.index("called back") < html.index("first message")


def test_log_call_and_reply_on_channel(client, staff, branch, django_capture_on_commit_callbacks):
    customer = CustomerFactory(owner=staff, branch=branch)
    conv = ConversationFactory(customer=customer, channel_account__channel="WHATSAPP")
    InteractionFactory(conversation=conv)
    client.force_login(staff)
    client.post(f"/customers/{customer.pk}/messages/", {"kind": "CALL", "text": "Discussed visa"})
    assert Interaction.objects.filter(channel="CALL", body="Discussed visa").exists()
    with django_capture_on_commit_callbacks(execute=True):
        client.post(
            f"/customers/{customer.pk}/messages/",
            {"kind": "REPLY", "channel": "WHATSAPP", "text": "Your visa is ready"},
        )
    reply = Interaction.objects.get(body="Your visa is ready")
    assert reply.conversation == conv and reply.delivery_status == "SENT"


def test_out_of_scope_profile_404(client, staff, make_user):
    other = CustomerFactory(owner=make_user())
    client.force_login(staff)
    assert client.get(f"/customers/{other.pk}/").status_code == 404


def test_travellers_json_warns_on_expiry(client, staff, branch):
    customer = CustomerFactory(owner=staff, branch=branch)
    TravellerFactory(
        customer=customer,
        passport_expiry_date=timezone.localdate() + dt.timedelta(days=30),
        passport_number="EB1111111",
    )
    client.force_login(staff)
    data = client.get(f"/api/customers/{customer.pk}/travellers/").json()
    assert data["travellers"][0]["passport_warning"] is True
    assert "EB1111111" not in data["travellers"][0]["passport"]


def test_consent_form(client, staff, branch):
    customer = CustomerFactory(owner=staff, branch=branch)
    client.force_login(staff)
    client.post(f"/customers/{customer.pk}/consent/", {"channel": "SMS", "status": "GRANTED"})
    assert customer.consents.get().status == "GRANTED"
