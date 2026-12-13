"""Company factories."""

import factory

from company.models import MessageTemplate


class MessageTemplateFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = MessageTemplate
        django_get_or_create = ("key", "channel")

    key = "BIRTHDAY"
    channel = "SMS"
    body = "Happy birthday, {customer_name}! – {company}"
    whatsapp_template_name = factory.LazyAttribute(
        lambda o: "greeting_v1" if o.channel == "WHATSAPP" else ""
    )
