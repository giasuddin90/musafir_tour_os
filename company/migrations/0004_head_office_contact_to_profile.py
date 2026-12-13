"""Data: copy the head office's contact details into a blank company profile.

Documents printed the branch's address, phone and email; without branches they print the
company profile's. A profile field someone already filled in is left alone.
"""

from typing import Any

from django.db import migrations

FIELDS = ("address", "phone", "email")


def copy_head_office(apps: Any, schema_editor: Any) -> None:
    """Fill blank profile fields from the first active branch (the head office)."""
    Branch = apps.get_model("company", "Branch")
    CompanyProfile = apps.get_model("company", "CompanyProfile")
    head = Branch.objects.filter(is_active=True, deleted_at__isnull=True).order_by("id").first()
    profile = CompanyProfile.objects.filter(pk=1).first()
    if head is None or profile is None:
        return
    blanks = [f for f in FIELDS if not getattr(profile, f) and getattr(head, f)]
    for field in blanks:
        setattr(profile, field, getattr(head, field))
    if blanks:
        profile.save(update_fields=blanks)


class Migration(migrations.Migration):

    dependencies = [
        ("company", "0003_alter_messagetemplate_key"),
    ]

    # Copied details stay on the profile when going back: they are still right.
    operations = [
        migrations.RunPython(copy_head_office, migrations.RunPython.noop),
    ]
