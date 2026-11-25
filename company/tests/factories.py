"""Company factories."""

import factory

from company.models import Branch, MessageTemplate


class BranchFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Branch
        django_get_or_create = ("code",)

    name = factory.Sequence(lambda n: f"Branch {n}")
    code = factory.Sequence(lambda n: "B" + "".join(chr(65 + int(d)) for d in f"{n:02d}"))
    address = "House 1, Road 2, Dhaka"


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
