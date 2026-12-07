"""Data migration: give the new device permissions to roles that already run HR settings.

Roles are seeded with `hr.*`, but existing role groups (including production, where a deploy only
runs `migrate`) were seeded before the device models existed. Every group that can change the HR
policy gets the device and punch permissions, which is what a fresh seed would give it.
"""

from __future__ import annotations

from typing import Any

from django.db import migrations

CODENAMES = [
    "view_biometricdevice",
    "add_biometricdevice",
    "change_biometricdevice",
    "delete_biometricdevice",
    "view_attendancepunch",
    "add_attendancepunch",
    "change_attendancepunch",
    "delete_attendancepunch",
]


def _new_permissions(apps: Any) -> list[Any]:
    # Permissions are normally created after all migrations (post_migrate); create them now.
    from django.contrib.auth.management import create_permissions

    # The migration app registry's config has no models_module, which create_permissions checks.
    config = apps.get_app_config("hr")
    stubbed = not hasattr(config, "models_module") or config.models_module is None
    if stubbed:
        config.models_module = True
    try:
        create_permissions(config, verbosity=0, apps=apps)
    finally:
        if stubbed:
            config.models_module = None
    Permission = apps.get_model("auth", "Permission")
    return list(Permission.objects.filter(content_type__app_label="hr", codename__in=CODENAMES))


def grant(apps: Any, schema_editor: Any) -> None:
    """Add the device permissions to every group holding `hr.change_hrpolicy`."""
    Group = apps.get_model("auth", "Group")
    perms = _new_permissions(apps)
    groups = Group.objects.filter(
        permissions__content_type__app_label="hr", permissions__codename="change_hrpolicy"
    ).distinct()
    for group in groups:
        group.permissions.add(*perms)


def revoke(apps: Any, schema_editor: Any) -> None:
    """Take the device permissions away from every group again."""
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    perms = list(Permission.objects.filter(content_type__app_label="hr", codename__in=CODENAMES))
    for group in Group.objects.filter(permissions__in=perms).distinct():
        group.permissions.remove(*perms)


class Migration(migrations.Migration):
    """Grant device permissions to HR-settings roles."""

    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
        ("hr", "0002_biometricdevice_attendancepunch"),
    ]

    operations = [migrations.RunPython(grant, revoke)]
