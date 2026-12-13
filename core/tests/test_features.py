"""Release switches (`features.json`): pages switched off leave the sidebar and answer 404."""

import itertools
import json
from importlib import import_module

import pytest
from django.conf import settings as django_settings
from django.core.exceptions import ImproperlyConfigured
from django.template import Context, Template
from django.urls import reverse

from core import features
from core.celery import app as celery_app
from core.checks import check_features
from core.dashboard import dashboard_context
from core.templatetags.menu import MENU
from reports.definitions import available

pytestmark = pytest.mark.django_db
_files = itertools.count()
# Jobs that keep the system itself running, whatever pages are live.
UNGATED_JOBS = {"messaging.tasks.requeue_stuck_inbound_events"}


@pytest.fixture
def switch(settings, tmp_path):
    """Use a features file with everything on except the given groups or items."""

    def _write(*off: str) -> dict:
        data = features.all_on()
        for key in off:
            if key in data:
                data[key]["enabled"] = False
            else:
                group = next(g for g, value in data.items() if key in value["items"])
                data[group]["items"][key] = False
        path = tmp_path / f"features-{next(_files)}.json"
        path.write_text(json.dumps(data))
        settings.FEATURES_FILE = str(path)
        return data

    return _write


def test_committed_file_lists_every_menu_item():
    data = json.loads((django_settings.BASE_DIR / "features.json").read_text())
    assert features.problems(data) == []


def test_without_a_file_every_page_is_on(settings):
    settings.FEATURES_FILE = ""
    assert all(features.is_on(item.url_name) for _key, _label, items in MENU for item in items)
    assert features.path_enabled("/invoices/")


def test_problems_name_missing_unknown_and_non_boolean_entries():
    data = features.all_on()
    del data["crm"]["items"]["crm:report"]
    data["sales"]["items"]["sales:nope"] = True
    data["vendors"]["enabled"] = "yes"
    data["extra"] = {"enabled": True, "items": {}}
    data["operations"]["items"] = []
    data["accounts"]["items"]["finance:expense-list"] = "yes"
    found = "\n".join(features.problems(data))
    assert "crm:report" in found
    assert "sales:nope" in found
    assert "vendors" in found
    assert "extra" in found
    assert '"operations": "items"' in found
    assert "finance:expense-list" in found
    assert features.problems([]) != []


def test_off_item_leaves_the_sidebar_and_answers_404(client, superadmin, switch):
    switch("crm:report")
    client.force_login(superadmin)
    html = client.get("/").content.decode()
    assert "/crm/report/" not in html
    assert "/leads/" in html
    assert client.get("/crm/report/").status_code == 404
    assert client.get("/leads/").status_code == 200


def test_off_group_hides_every_item_in_it(client, superadmin, switch):
    switch("people")
    client.force_login(superadmin)
    html = client.get("/").content.decode()
    assert "/hr/employees/" not in html
    assert "/reports/" not in html
    assert client.get("/hr/").status_code == 404
    assert client.get("/hr/employees/").status_code == 404


def test_longest_prefix_decides(switch):
    switch("vendors:list")
    assert not features.path_enabled("/vendors/")
    assert not features.path_enabled("/vendors/some-vendor/")
    assert features.path_enabled("/vendors/dues/")


def test_share_links_and_portals_follow_their_page(switch):
    switch("sales:invoice-list", "investments:investor-list")
    assert not features.path_enabled("/s/i/abc/")
    assert not features.path_enabled("/investor/")
    assert features.path_enabled("/s/r/abc/")


def test_paths_outside_the_menu_stay_open(switch):
    switch("crm", "sales")
    for path in ("/", "/me/", "/api/customers/search/", "/notifications/"):
        assert features.path_enabled(path)


def test_query_strings_are_ignored(switch):
    switch("crm:followup-list")
    assert not features.path_enabled("/follow-ups/?overdue=1")


def test_item_missing_from_the_file_is_off(settings, tmp_path):
    data = features.all_on()
    del data["crm"]["items"]["crm:report"]
    path = tmp_path / "features.json"
    path.write_text(json.dumps(data))
    settings.FEATURES_FILE = str(path)
    assert not features.is_on("crm:report")
    assert features.is_on("crm:lead-list")


def test_unknown_key_is_a_programming_error(settings):
    settings.FEATURES_FILE = ""
    with pytest.raises(KeyError):
        features.is_on("crm:nope")


def test_missing_or_broken_file_fails_loudly(settings, tmp_path):
    settings.FEATURES_FILE = str(tmp_path / "nope.json")
    with pytest.raises(ImproperlyConfigured):
        features.is_on("crm:lead-list")
    broken = tmp_path / "broken.json"
    broken.write_text("{not json")
    settings.FEATURES_FILE = str(broken)
    with pytest.raises(ImproperlyConfigured):
        features.is_on("crm:lead-list")


def test_feature_on_filter_takes_a_key_or_a_path(switch):
    switch("crm:report")
    template = Template(
        "{% load features %}"
        "{% if 'crm:report'|feature_on %}key{% endif %}"
        "{% if '/crm/report/'|feature_on %}path{% endif %}"
        "{% if 'crm:lead-list'|feature_on %}leads{% endif %}"
    )
    assert template.render(Context()) == "leads"


def test_dashboard_drops_tiles_actions_and_panels_of_off_pages(client, superadmin, switch):
    switch("sales:invoice-list", "crm:followup-list", "crm:lead-list")
    context = dashboard_context(superadmin)
    assert "recent_invoices" not in context
    assert "follow_ups" not in context
    assert "pipeline" not in context
    links = [f["url"] for f in context["figures"]] + [a["url"] for a in context["attention"]]
    links += [a["url"] for a in context["quick_actions"]]
    assert all(features.path_enabled(url) for url in links)
    assert "receivable" not in [f["key"] for f in context["figures"]]
    assert reverse("sales:invoice-new") not in [a["url"] for a in context["quick_actions"]]
    client.force_login(superadmin)
    assert reverse("crm:lead-new") not in client.get("/").content.decode()


def test_every_report_names_real_pages():
    from reports.definitions import REPORTS

    for report in REPORTS:
        assert report.pages, f"{report.key} names no page"
        for key in report.pages:
            features.is_on(key)  # raises for a key that is not a sidebar item


def test_reports_of_off_pages_are_hidden(client, superadmin, switch):
    switch("investments:loan-list")
    keys = [report.key for report in available(superadmin)]
    assert "loans" not in keys
    assert "receivables" in keys
    client.force_login(superadmin)
    assert client.get(reverse("reports:report", args=["loans"])).status_code == 404


def test_every_scheduled_job_names_its_page():
    for entry in celery_app.conf.beat_schedule.values():
        if entry["task"] in UNGATED_JOBS:
            continue
        module, name = entry["task"].rsplit(".", 1)
        task = getattr(import_module(module), name)
        key = getattr(task.run, "feature_key", None)
        assert key is not None, f"{entry['task']} does not name its page"
        features.is_on(key)  # a real menu item


def test_scheduled_job_skips_when_its_page_is_off(switch, monkeypatch):
    calls = []
    monkeypatch.setattr("vendors.services.alert_vendor_dues", lambda: calls.append(1) or 5)
    from vendors.tasks import alert_vendor_dues

    switch("vendors:dues")
    assert alert_vendor_dues() == 0
    assert calls == []
    switch()
    assert alert_vendor_dues() == 5
    assert calls == [1]


def test_system_check_reports_a_bad_file(settings, tmp_path, switch):
    settings.FEATURES_FILE = ""
    assert check_features(None) == []
    switch()
    assert check_features(None) == []
    data = features.all_on()
    del data["crm"]
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(data))
    settings.FEATURES_FILE = str(path)
    errors = check_features(None)
    assert errors and all(error.id == "core.E101" for error in errors)
    settings.FEATURES_FILE = str(tmp_path / "missing.json")
    assert [error.id for error in check_features(None)] == ["core.E101"]
