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


def test_profile_timeline_in_date_order(client, staff):
    customer = CustomerFactory(owner=staff)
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


def test_log_call_and_reply_on_channel(client, staff, django_capture_on_commit_callbacks):
    customer = CustomerFactory(owner=staff)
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


def test_travellers_json_warns_on_expiry(client, staff):
    customer = CustomerFactory(owner=staff)
    TravellerFactory(
        customer=customer,
        passport_expiry_date=timezone.localdate() + dt.timedelta(days=30),
        passport_number="EB1111111",
    )
    client.force_login(staff)
    data = client.get(f"/api/customers/{customer.pk}/travellers/").json()
    assert data["travellers"][0]["passport_warning"] is True
    assert "EB1111111" not in data["travellers"][0]["passport"]


def test_consent_form(client, staff):
    customer = CustomerFactory(owner=staff)
    client.force_login(staff)
    client.post(f"/customers/{customer.pk}/consent/", {"channel": "SMS", "status": "GRANTED"})
    assert customer.consents.get().status == "GRANTED"


def test_profile_flags_passport_expiry_in_words(client, staff):
    """A passport inside the warning window says "Expires soon"; a past one says "Expired"."""
    customer = CustomerFactory(owner=staff)
    TravellerFactory(
        customer=customer,
        relation="SELF",
        passport_number="EB1111111",
        passport_expiry_date=timezone.localdate() + dt.timedelta(days=30),
    )
    TravellerFactory(
        customer=customer,
        relation="SPOUSE",
        passport_number="EB2222222",
        passport_expiry_date=timezone.localdate() - dt.timedelta(days=3),
    )
    client.force_login(staff)
    html = client.get(f"/customers/{customer.pk}/").content.decode()
    assert "Expires soon" in html
    travellers = client.get(f"/customers/{customer.pk}/?tab=travellers").content.decode()
    assert "Expires soon" in travellers and "Expired" in travellers


def test_list_hides_balance_without_sales_access(client, staff):
    """Staff who can't see invoices get no balance column in the list pane."""
    CustomerFactory(owner=staff, name="Nasima Akter")
    client.force_login(staff)
    html = client.get("/customers/").content.decode()
    assert "Nasima Akter" in html
    assert "cust-row__bal" not in html


def test_picking_a_customer_swaps_the_profile_in_place(client, staff):
    """The customer-split module swaps the profile beside the list, keeping the row selected."""
    customer = CustomerFactory(owner=staff, name="Nasima Akter")
    client.force_login(staff)
    html = client.get("/customers/").content.decode()
    assert 'data-module="customer-split"' in html
    assert f'data-customer="{customer.pk}"' in html
    assert 'data-customer-view=""' in html
    html = client.get(f"/customers/{customer.pk}/").content.decode()
    assert 'data-module="customer-split"' in html
    assert f'data-customer-view="{customer.pk}"' in html
    row = html.split(f'data-customer="{customer.pk}"', 1)[1].split(">", 1)[0]
    assert 'aria-current="page"' in row


def test_new_customer_from_invoice_picker_returns_to_invoice(client, make_user):
    """ "Add as new customer" on the invoice's Bill to step prefills and comes back to the invoice."""
    from customers.models import Customer

    user = make_user(
        perms=["customers.add_customer", "customers.view_customer", "sales.add_invoice"],
        levels={Module.CUSTOMERS: DataLevel.COMPANY, Module.SALES: DataLevel.COMPANY},
    )
    client.force_login(user)
    html = client.get(
        "/customers/new/", {"then": "invoice", "name": "Karim Uddin"}
    ).content.decode()
    assert 'value="Karim Uddin"' in html and 'name="then" value="invoice"' in html
    assert 'href="/invoices/new/"' in html  # Cancel goes back to the picker
    phone = client.get("/customers/new/", {"then": "invoice", "phone": "01711000009"})
    assert 'value="01711000009"' in phone.content.decode()
    resp = client.post(
        "/customers/new/",
        {
            "name": "Karim Uddin",
            "customer_type": "INDIVIDUAL",
            "primary_phone": "01711000009",
            "then": "invoice",
        },
    )
    customer = Customer.objects.get(name="Karim Uddin")
    assert resp.status_code == 302
    assert resp["Location"] == f"/invoices/new/?customer={customer.pk}"


def test_new_customer_ignores_then_without_invoice_access(client, staff, make_user):
    from customers.models import Customer

    user = make_user(
        perms=["customers.add_customer", "customers.view_customer"],
        levels={Module.CUSTOMERS: DataLevel.COMPANY},
    )
    client.force_login(user)
    resp = client.post(
        "/customers/new/",
        {
            "name": "Karim Uddin",
            "customer_type": "INDIVIDUAL",
            "primary_phone": "01711000009",
            "then": "invoice",
        },
    )
    customer = Customer.objects.get(name="Karim Uddin")
    assert resp["Location"] == f"/customers/{customer.pk}/"
