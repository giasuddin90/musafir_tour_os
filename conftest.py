"""Shared pytest fixtures: isolated media, console providers, cleared cache, user builder."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import pytest
from django.contrib.auth.models import Group, Permission
from django.core.cache import cache

from core.constants import DataLevel


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup: Any, django_db_blocker: Any) -> None:
    """The test database, with the rows data migrations seed even when it was reused."""
    from core.tests.migration_helpers import reseed_reference_rows

    with django_db_blocker.unblock():
        reseed_reference_rows()


@pytest.fixture(autouse=True)
def _isolated(settings: Any, tmp_path: Any) -> Any:
    """Every test gets its own media folder, console providers and an empty cache."""
    settings.MEDIA_ROOT = str(tmp_path / "media")
    settings.MESSAGING_PROVIDER = "console"
    settings.SMS_PROVIDER = "console"
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.CELERY_TASK_ALWAYS_EAGER = True
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def branch(db: Any) -> Any:
    """The Dhaka branch."""
    from company.tests.factories import BranchFactory

    return BranchFactory(name="Dhaka", code="DHK")


@pytest.fixture
def other_branch(db: Any) -> Any:
    """The Chattogram branch."""
    from company.tests.factories import BranchFactory

    return BranchFactory(name="Chattogram", code="CTG")


def grant(user: Any, perms: Iterable[str]) -> None:
    """Add `app_label.codename` permissions to the user's role group."""
    group: Group = user.role.group
    for perm in perms:
        app_label, codename = perm.split(".")
        group.permissions.add(
            Permission.objects.get(content_type__app_label=app_label, codename=codename)
        )
    for attr in ("_perm_cache", "_user_perm_cache", "_group_perm_cache"):
        if hasattr(user, attr):
            delattr(user, attr)


@pytest.fixture
def make_user(db: Any, branch: Any) -> Any:
    """Build a staff user with permissions and data levels: make_user(perms=[...], levels={...})."""
    from users.models import Role, RoleModuleScope
    from users.tests.factories import UserFactory

    counter = {"n": 0}

    def _make(
        perms: Iterable[str] = (),
        levels: dict[str, str] | None = None,
        *,
        user_branch: Any = None,
        reports_to: Any = None,
        superuser: bool = False,
        name: str = "",
        discount_limit: str = "0",
    ) -> Any:
        counter["n"] += 1
        group = Group.objects.create(name=f"role-{counter['n']}-{name or 'staff'}")
        role = Role.objects.create(
            name=f"Role {counter['n']} {name}", group=group, discount_limit_percent=discount_limit
        )
        for module, level in (levels or {}).items():
            RoleModuleScope.objects.create(role=role, module=module, data_level=level)
        user = UserFactory(
            role=role,
            is_superuser=superuser,
            is_staff=superuser,
            full_name=name or f"Staff {counter['n']}",
            staff_profile__branch=user_branch or branch,
            staff_profile__reports_to=reports_to,
        )
        grant(user, perms)
        return user

    return _make


@pytest.fixture
def superadmin(make_user: Any) -> Any:
    """The super admin."""
    return make_user(superuser=True, name="Super Admin")


COMPANY = DataLevel.COMPANY
