"""Vendor factories."""

import factory

from vendors.models import Vendor


class VendorFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Vendor

    name = factory.Sequence(lambda n: f"Vendor {n}")
    vendor_type = "CONSOLIDATOR"
