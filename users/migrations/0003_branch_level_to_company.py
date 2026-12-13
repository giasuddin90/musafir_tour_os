"""Data: roles that saw a module at Branch level now see it at Company level.

The company has one office, so a branch-wide view was already the whole company.
"""

from typing import Any

from django.db import migrations


def branch_to_company(apps: Any, schema_editor: Any) -> None:
    """Move every BRANCH data level to COMPANY."""
    RoleModuleScope = apps.get_model("users", "RoleModuleScope")
    RoleModuleScope.objects.filter(data_level="BRANCH").update(data_level="COMPANY")


class Migration(migrations.Migration):

    dependencies = [
        ("users", "0002_alter_rolemodulescope_module"),
    ]

    # The reverse can't tell which roles were Branch level, so it leaves them at Company.
    operations = [
        migrations.RunPython(branch_to_company, migrations.RunPython.noop),
    ]
