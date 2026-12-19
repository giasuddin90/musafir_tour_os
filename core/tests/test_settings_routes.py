"""Every settings list / create screen answers for the super admin and is hidden from staff (Constitution IV)."""

import pytest

pytestmark = pytest.mark.django_db
ROUTES = [
    ("/settings/company/", "includes/settings_form.html"),
    ("/settings/preferences/", "includes/settings_form.html"),
    ("/settings/templates/", "includes/settings_list.html"),
    ("/settings/templates/new/", "includes/settings_form.html"),
    ("/settings/users/", "includes/settings_list.html"),
    ("/settings/users/new/", "includes/settings_form.html"),
    ("/settings/roles/", "includes/settings_list.html"),
    ("/settings/roles/new/", "users/settings/role_form.html"),
    ("/settings/assignment-rules/", "includes/settings_list.html"),
    ("/settings/assignment-rules/new/", "includes/settings_form.html"),
    ("/settings/loss-reasons/", "includes/settings_list.html"),
    ("/settings/loss-reasons/new/", "includes/settings_form.html"),
    ("/settings/lead-sources/", "includes/settings_list.html"),
    ("/settings/lead-sources/new/", "includes/settings_form.html"),
    ("/settings/campaign-tags/", "includes/settings_list.html"),
    ("/settings/campaign-tags/new/", "includes/settings_form.html"),
    ("/settings/channels/", "includes/settings_list.html"),
    ("/settings/channels/new/", "includes/settings_form.html"),
    ("/settings/services/", "sales/settings/service_list.html"),
    ("/settings/services/new/", "sales/settings/service_form.html"),
    ("/settings/money-accounts/", "includes/settings_list.html"),
    ("/settings/money-accounts/new/", "includes/settings_form.html"),
    ("/settings/expense-categories/", "includes/settings_list.html"),
    ("/settings/expense-categories/new/", "includes/settings_form.html"),
    ("/settings/countries/", "includes/settings_list.html"),
    ("/settings/countries/new/", "includes/settings_form.html"),
    ("/settings/audit/", "audit/audit_list.html"),
]


@pytest.mark.parametrize("url,template", ROUTES)
def test_super_admin_and_access_rule(client, superadmin, make_user, url, template):
    client.force_login(superadmin)
    response = client.get(url)
    assert response.status_code == 200
    assert template in [t.name for t in response.templates]
    client.force_login(make_user())
    assert client.get(url).status_code == 404
    client.logout()
    assert client.get(url).status_code == 302


@pytest.mark.parametrize("url", ["/settings/branches/", "/settings/branches/new/"])
def test_branch_settings_are_gone(client, superadmin, url):
    client.force_login(superadmin)
    assert client.get(url).status_code == 404


def test_create_rule_channel_service_account(client, superadmin, make_user):
    from crm.models import AssignmentRule, LossReason
    from finance.models import MoneyAccount
    from messaging.models import ChannelAccount
    from sales.models import ServiceItem

    client.force_login(superadmin)
    exec_ = make_user()
    assert (
        client.post(
            "/settings/assignment-rules/new/",
            {
                "name": "Visa",
                "priority": 1,
                "service": "VISA",
                "strategy": "ROUND_ROBIN",
                "pool": [exec_.pk],
                "is_active": "on",
            },
        ).status_code
        == 302
    )
    assert (
        client.post(
            "/settings/loss-reasons/new/", {"name": "Price", "sort_order": 1, "is_active": "on"}
        ).status_code
        == 302
    )
    assert (
        client.post(
            "/settings/channels/new/",
            {
                "channel": "WHATSAPP",
                "display_name": "WA",
                "external_id": "123",
                "env_prefix": "wa_main",
                "is_active": "on",
            },
        ).status_code
        == 302
    )
    assert (
        client.post(
            "/settings/services/new/",
            {
                "name": "Air ticket",
                "service_type": "AIR_TICKET",
                "sort_order": 0,
                "is_active": "on",
            },
        ).status_code
        == 302
    )
    assert (
        client.post(
            "/settings/money-accounts/new/", {"name": "Cash", "kind": "CASH", "is_active": "on"}
        ).status_code
        == 302
    )
    assert AssignmentRule.objects.get().pool.get() == exec_
    assert (
        LossReason.objects.exists()
        and ServiceItem.objects.exists()
        and MoneyAccount.objects.exists()
    )
    assert ChannelAccount.objects.get().env_prefix == "WA_MAIN"
