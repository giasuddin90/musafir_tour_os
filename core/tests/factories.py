"""Core factories."""

import factory

from core.models import Notification


class NotificationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Notification

    kind = "LEAD_ASSIGNED"
    text = "A lead was assigned to you"
    url = "/leads/"
