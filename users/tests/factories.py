"""User factories."""

import factory
from django.contrib.auth.models import Group

from company.tests.factories import BranchFactory
from users.models import Role, StaffProfile, User


class RoleFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Role

    name = factory.Sequence(lambda n: f"Role {n}")
    group = factory.LazyAttribute(lambda o: Group.objects.create(name=f"group-{o.name}"))


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User
        skip_postgeneration_save = True

    email = factory.Sequence(lambda n: f"staff{n}@musafir.test")
    full_name = factory.Sequence(lambda n: f"Staff {n}")
    password = factory.PostGenerationMethodCall("set_password", "Passw0rd!x")
    staff_profile = factory.RelatedFactory(
        "users.tests.factories.StaffProfileFactory", factory_related_name="user"
    )

    @factory.post_generation
    def _save(self, create, extracted, **kwargs):
        if create:
            self.save()


class StaffProfileFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = StaffProfile

    user = factory.SubFactory(UserFactory, staff_profile=None)
    branch = factory.SubFactory(BranchFactory)
    designation = "Sales Executive"
