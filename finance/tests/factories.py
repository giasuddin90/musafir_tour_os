"""Finance factories."""

import factory

from finance.models import MoneyAccount


class MoneyAccountFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = MoneyAccount

    name = factory.Sequence(lambda n: f"Account {n}")
    kind = "CASH"
    branch = None
