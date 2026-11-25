"""T159: passport and NID numbers never reach the logs (quickstart X.4, Constitution VI)."""

import io
import logging

import pytest

from core.logging import RedactIdentityFilter, redact

pytestmark = pytest.mark.django_db


@pytest.fixture
def log_stream():
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.addFilter(RedactIdentityFilter())
    root = logging.getLogger()
    root.addHandler(handler)
    yield stream
    root.removeHandler(handler)


def test_redact():
    assert "EB1234567" not in redact("passport EB1234567 and nid 1990123456789")
    assert redact("invoice INV-DHK-2026-00001") == "invoice INV-DHK-2026-00001"


def test_demo_flows_do_not_log_identity_numbers(client, make_user, log_stream, settings):
    from customers.tests.factories import CustomerFactory, TravellerFactory
    from messaging.providers.sms import ConsoleSmsProvider

    user = make_user(perms=["customers.view_customer"])
    customer = CustomerFactory(owner=user)
    TravellerFactory(customer=customer, passport_number="EB7654321", nid_number="1990123456789")
    client.force_login(user)
    client.get("/customers/?q=EB7654321")
    client.get("/customers/EB7654321/")  # 404 is logged by django.request
    ConsoleSmsProvider().send("+8801711000000", "Your passport EB7654321 is ready")
    logging.getLogger("musafir.test").warning("Passport %s, NID %s", "EB7654321", "1990123456789")
    output = log_stream.getvalue()
    assert output
    assert "EB7654321" not in output and "1990123456789" not in output
