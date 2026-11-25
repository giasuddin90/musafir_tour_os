"""T019: company services."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from company.models import MessageTemplate
from company.services import clear_settings_cache, get_settings, render_template
from company.tests.factories import MessageTemplateFactory
from core.exceptions import DomainError

pytestmark = pytest.mark.django_db


def test_get_settings_is_cached(django_assert_num_queries):
    clear_settings_cache()
    get_settings()
    with django_assert_num_queries(0):
        get_settings()


def test_render_template_fills_values():
    MessageTemplateFactory(
        key="BIRTHDAY", channel="SMS", body="Happy birthday, {customer_name}! – {company}"
    )
    rendered = render_template("BIRTHDAY", "SMS", {"customer_name": "Rahim", "secret": "x"})
    assert rendered.body == "Happy birthday, Rahim! – Musafir Tours"
    assert rendered.params == ["Rahim", "Musafir Tours"]


def test_unknown_placeholder_is_refused_on_clean():
    template = MessageTemplate(key="BIRTHDAY", channel="SMS", body="Hi {passport_number}")
    with pytest.raises(ValidationError):
        template.full_clean()


def test_missing_template_raises():
    with pytest.raises(DomainError) as err:
        render_template("ANNIVERSARY", "SMS", {})
    assert err.value.code == "TEMPLATE_MISSING"


def test_whatsapp_template_needs_name_in_database():
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            MessageTemplate.objects.create(key="BIRTHDAY", channel="WHATSAPP", body="Hi")
