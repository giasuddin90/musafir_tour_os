"""Customer factories."""

import factory

from company.tests.factories import BranchFactory
from customers.models import Customer, Traveller


class CustomerFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Customer

    name = factory.Sequence(lambda n: f"Customer {n}")
    primary_phone = factory.Sequence(lambda n: f"0171{n:07d}")
    branch = factory.SubFactory(BranchFactory)
    owner = None


class TravellerFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Traveller

    customer = factory.SubFactory(CustomerFactory)
    full_name = factory.Sequence(lambda n: f"Traveller {n}")
    passport_number = factory.Sequence(lambda n: f"EB{n:07d}")
