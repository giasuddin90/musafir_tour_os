"""The shared settings list: typed cells, the name as the link, status badges and empty states."""

import pytest

pytestmark = pytest.mark.django_db


def _get(client, user, url):
    client.force_login(user)
    return client.get(url)


def test_cells_are_typed_and_the_first_text_cell_is_the_link(client, superadmin):
    from crm.models import LossReason

    LossReason.objects.create(name="Price too high", sort_order=3)
    LossReason.objects.create(name="Went elsewhere", sort_order=4, is_active=False)
    response = _get(client, superadmin, "/settings/loss-reasons/")
    headers = response.context["headers"]
    assert [(h["label"], h["num"]) for h in headers] == [
        ("Order", True),
        ("Name", False),
        ("Status", False),
    ]
    first, second = response.context["rows"]
    assert [c["kind"] for c in first["cells"]] == ["num", "text", "status"]
    assert first["link_index"] == 1
    assert [c["value"] for c in second["cells"]] == [4, "Went elsewhere", False]
    html = response.content.decode()
    assert 'class="mf-settings-list__link stretched-link"' in html
    assert ">Price too high</a>" in html
    assert "mf-status--inactive" in html
    assert ">Edit<" not in html


def test_other_booleans_read_yes_or_no(client, superadmin):
    response = _get(client, superadmin, "/settings/roles/")
    kinds = {c["kind"] for row in response.context["rows"] for c in row["cells"]}
    assert "bool" in kinds
    assert "status" not in kinds


def test_empty_list_names_what_is_missing(client, superadmin):
    html = _get(client, superadmin, "/settings/loss-reasons/").content.decode()
    assert "No loss reasons yet." in html
    assert "Nothing here yet." not in html


def test_search_with_no_match_says_so_and_offers_to_clear(client, superadmin):
    html = _get(client, superadmin, "/settings/lead-sources/?q=zzzz").content.decode()
    assert "Nothing matches “zzzz”." in html
    assert 'href="/settings/lead-sources/">Clear search</a>' in html


def test_settings_form_puts_cancel_before_the_one_primary_button(client, superadmin):
    html = _get(client, superadmin, "/settings/loss-reasons/new/").content.decode()
    foot = html[html.index('class="mf-form-foot"') :]
    assert foot.index("Cancel") < foot.index('class="btn btn-primary"')
    assert html.count("btn btn-primary") == 1
    assert 'class="mf-settings-form"' in html
