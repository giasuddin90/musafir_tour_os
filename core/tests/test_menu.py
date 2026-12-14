"""T049: the sidebar shows only permitted modules (US1-1)."""

import pytest

pytestmark = pytest.mark.django_db


def test_sales_executive_menu(client, make_user):
    exec_ = make_user(perms=["crm.view_lead", "customers.view_customer"])
    client.force_login(exec_)
    html = client.get("/").content.decode()
    assert "/leads/" in html
    assert "/customers/" in html
    assert "/accounts/profit-loss/" not in html
    assert "/settings/users/" not in html


def test_owner_menu_has_settings(client, superadmin):
    client.force_login(superadmin)
    html = client.get("/").content.decode()
    assert "/settings/users/" in html
    assert "/settings/audit/" in html


def _current_links(html: str) -> list[str]:
    """Hrefs of the sidebar links marked as the current page."""
    import re

    return re.findall(r'href="([^"]+)" aria-current="page"', html)


def test_nested_prefix_marks_only_the_most_specific_item(client, superadmin):
    """/vendors/dues/ sits under /vendors/: only Vendor dues is current, not Vendors too."""
    client.force_login(superadmin)
    assert _current_links(client.get("/vendors/dues/").content.decode()) == ["/vendors/dues/"]
    assert _current_links(client.get("/vendors/").content.decode()) == ["/vendors/"]
