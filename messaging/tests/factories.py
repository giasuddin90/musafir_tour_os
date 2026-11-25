"""Messaging factories."""

import factory
from django.utils import timezone

from company.tests.factories import BranchFactory
from customers.tests.factories import CustomerFactory
from messaging.models import ChannelAccount, Conversation, Interaction


class ChannelAccountFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ChannelAccount

    channel = "WHATSAPP"
    display_name = "Musafir WhatsApp"
    external_id = factory.Sequence(lambda n: f"10000{n}")
    env_prefix = "WA_MAIN"


class ConversationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Conversation

    channel_account = factory.SubFactory(ChannelAccountFactory)
    contact_external_id = factory.Sequence(lambda n: f"88017{n:08d}")
    contact_name = "Contact"
    customer = factory.SubFactory(CustomerFactory)
    branch = factory.SubFactory(BranchFactory)


class InteractionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Interaction

    customer = factory.SelfAttribute("conversation.customer")
    conversation = factory.SubFactory(ConversationFactory)
    channel = "WHATSAPP"
    direction = "INBOUND"
    message_type = "TEXT"
    body = "Hello"
    occurred_at = factory.LazyFunction(timezone.now)
