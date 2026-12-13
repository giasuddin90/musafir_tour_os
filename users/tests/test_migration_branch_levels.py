"""Data migration users 0003: Branch data levels become Company."""

import pytest

from core.tests.migration_helpers import latest, migrate

BEFORE = [("users", "0002_alter_rolemodulescope_module")]
AFTER = [("users", "0003_branch_level_to_company")]


@pytest.mark.django_db(transaction=True)
def test_branch_levels_become_company_and_others_stay():
    back_to = latest("users")
    try:
        apps = migrate(BEFORE)
        Group = apps.get_model("auth", "Group")
        Role = apps.get_model("users", "Role")
        Scope = apps.get_model("users", "RoleModuleScope")
        role = Role.objects.create(name="Branch manager", group=Group.objects.create(name="bm"))
        Scope.objects.create(role=role, module="CRM", data_level="BRANCH")
        Scope.objects.create(role=role, module="SALES", data_level="TEAM")

        apps = migrate(AFTER)
        Scope = apps.get_model("users", "RoleModuleScope")
        levels = dict(Scope.objects.filter(role_id=role.pk).values_list("module", "data_level"))
        assert levels == {"CRM": "COMPANY", "SALES": "TEAM"}
    finally:
        migrate(back_to)
