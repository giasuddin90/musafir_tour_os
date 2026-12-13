"""CRM report links: every linked figure opens a list with exactly that many records."""

import datetime as dt

import pytest
import time_machine

from core.constants import DataLevel, Module
from crm.models import FollowUp, LeadStageChange, LossReason
from crm.reports import ReportFilters, build
from crm.tests.test_crm_report import NOW, at, lost, make_lead, won

pytestmark = pytest.mark.django_db
NOV = ReportFilters(dt.date(2026, 11, 1), dt.date(2026, 11, 30))
BOSS_PERMS = ["crm.view_lead", "crm.assign_lead", "crm.view_followup"]
SELLER_PERMS = ["crm.view_lead", "crm.change_lead"]


@pytest.fixture
def boss(make_user):
    return make_user(perms=BOSS_PERMS, levels={Module.CRM: DataLevel.COMPANY}, name="Boss")


@pytest.fixture
def asha(make_user):
    return make_user(perms=SELLER_PERMS, levels={Module.CRM: DataLevel.OWN}, name="Asha")


@pytest.fixture
def babul(make_user):
    return make_user(perms=SELLER_PERMS, levels={Module.CRM: DataLevel.OWN}, name="Babul")


@pytest.fixture
def business(asha, babul):
    """November for Asha and Babul, plus older leads and follow-ups the links must leave out."""
    with time_machine.travel(NOW, tick=False):
        return _business(asha, babul)


def _business(asha, babul):
    price = LossReason.objects.create(name="Price too high")
    added = make_lead(asha, at(2), stage="CONTACTED")
    LeadStageChange.objects.create(lead=added, to_stage="NEW", changed_by=asha, reason="CREATED")
    make_lead(asha, at(3), source_id="WHATSAPP")  # new, nobody has replied
    make_lead(asha, at(10, 10), stage="QUALIFIED")  # arrived in October
    won(asha, at(4), at(9))
    won(asha, at(5, 10), at(11))  # arrived in October, won in November
    won(asha, at(5, 10), at(20, 10))  # won in October
    lost(babul, at(6), at(12), price, service="TOUR")
    make_lead(None, at(7), source_id="WHATSAPP")
    lost(None, at(7), at(8), price, source_id="WHATSAPP")
    FollowUp.objects.create(
        lead=added, assigned_to=asha, due_at=at(8), status="DONE", completed_at=at(8)
    )
    FollowUp.objects.create(
        lead=added, assigned_to=asha, due_at=at(1), status="DONE", completed_at=at(1, 10)
    )  # done in October
    FollowUp.objects.create(lead=added, assigned_to=asha, due_at=at(20))  # overdue
    FollowUp.objects.create(lead=added, assigned_to=asha, due_at=at(30))  # not due yet
    return {"added": added}


def count_at(client, url: str) -> int:
    response = client.get(url)
    assert response.status_code == 200, url
    return response.context["page_obj"].paginator.count


@time_machine.travel(NOW, tick=False)
def test_staff_figures_open_exactly_their_records(client, boss, asha, babul, business):
    client.force_login(boss)
    report = build(boss, NOV)
    rows = {r.user: r for r in report.staff}

    figures = (
        "total",
        "assigned",
        "new",
        "added",
        "open",
        "no_next_step",
        "won",
        "lost",
        "follow_ups_due",
        "follow_ups_done",
        "overdue",
    )
    for row in (rows[asha], rows[babul]):
        for figure in figures:
            assert count_at(client, row.urls[figure]) == getattr(row, figure), (row.user, figure)
    unowned = rows[None]
    for figure in ("total", "assigned", "new", "open", "no_next_step", "won", "lost"):
        assert count_at(client, unowned.urls[figure]) == getattr(unowned, figure), figure
    # Nobody adds or follows up as "unassigned", so those figures have no link.
    no_link = ("added", "follow_ups_due", "follow_ups_done", "overdue")
    assert {f: unowned.urls[f] for f in no_link} == dict.fromkeys(no_link, "")
    a = rows[asha]
    assert (a.new, a.added, a.won, a.follow_ups_done, a.overdue) == (3, 1, 2, 1, 1)
    # Due in November, done or not: the 1, 8, 20 and 30 November ones.
    assert a.follow_ups_due == 4


@time_machine.travel(NOW, tick=False)
def test_tiles_and_breakdowns_open_exactly_their_records(client, boss, business):
    client.force_login(boss)
    report = build(boss, NOV)

    tiles = {
        "new": report.new,
        "won": report.won,
        "open": report.pipeline_total,
        "not_replied": report.not_replied,
        "unassigned": report.unassigned,
        "no_next_step": report.no_next_step,
        "overdue": report.overdue,
    }
    for name, value in tiles.items():
        assert count_at(client, report.urls[name]) == value, name
    for row in report.channels + report.services:
        for figure in ("new", "won", "lost"):
            assert count_at(client, row.urls[figure]) == getattr(row, figure), (row.key, figure)


@time_machine.travel(NOW, tick=False)
def test_links_keep_the_report_filters(client, boss, asha, business):
    client.force_login(boss)
    f = ReportFilters(NOV.start, NOV.end, "TOUR", "PHONE")
    report = build(boss, f)

    assert report.lost == 1
    assert count_at(client, report.services[0].urls["lost"]) == 1
    assert count_at(client, report.urls["overdue"]) == report.overdue == 0


@time_machine.travel(NOW, tick=False)
def test_page_links_figures_not_names(client, boss, asha, business):
    client.force_login(boss)
    html = client.get("/crm/report/employees/").content.decode()
    row = build(boss, NOV)
    a = {r.user: r for r in row.staff}[asha]

    assert "stretched-link" not in html.split('id="crr-team"')[1].split("</table>")[0]
    assert f'href="{a.urls["won"].replace("&", "&amp;")}"' in html
    assert f'href="{a.urls["overdue"].replace("&", "&amp;")}"' in html


@time_machine.travel(NOW, tick=False)
def test_lead_list_shows_the_new_filters_as_chips(client, boss, asha):
    client.force_login(boss)
    response = client.get(
        f"/leads/?owner={asha.pk}&stage=WON&closed_from=2026-11-01&closed_to=2026-11-30"
        f"&arrived_from=2026-11-01&arrived_to=2026-11-30&open=1&no_next=1&no_reply=1"
        f"&added_by={asha.pk}"
    )

    chips = dict(response.context["active_filters"])
    assert "Closed 1 Nov – 30 Nov 2026" in chips
    assert "Arrived 1 Nov – 30 Nov 2026" in chips
    assert {"No next step", "No reply yet", "Added by Asha"} <= set(chips)
    assert "Open only" not in chips  # implied by "no next step"
    without_closed = chips["Closed 1 Nov – 30 Nov 2026"]
    assert "closed_from" not in without_closed and "closed_to" not in without_closed
    assert "arrived_from" in without_closed
    html = response.content.decode()
    assert 'type="hidden" name="closed_from" value="2026-11-01"' in html


@time_machine.travel(NOW, tick=False)
def test_lead_list_ignores_bad_filter_values(client, boss, asha, business):
    client.force_login(boss)
    everything = count_at(client, "/leads/")
    assert count_at(client, "/leads/?closed_from=nope&arrived_to=2026-13-45&added_by=x") == (
        everything
    )


@time_machine.travel(NOW, tick=False)
def test_score_tabs_count_closed_leads_on_a_closed_list(client, boss, asha, business):
    client.force_login(boss)
    response = client.get("/leads/?stage=WON")
    tabs = response.context["score_tabs"]
    assert tabs[0]["count"] == 3


@time_machine.travel(NOW, tick=False)
def test_follow_ups_page_shows_the_new_filters_as_chips(client, boss, asha):
    client.force_login(boss)
    response = client.get(
        f"/follow-ups/?status=DONE&assigned={asha.pk}&done_from=2026-11-01&done_to=2026-11-30"
        "&about=lead&service=TOUR&source=PHONE"
    )

    chips = dict(response.context["active_filters"])
    assert {"Asha", "Done 1 Nov – 30 Nov 2026", "Lead follow-ups"} <= set(chips)
    assert "assigned" not in chips["Asha"] and "done_from" in chips["Asha"]
    html = response.content.decode()
    assert "Remove filter" in html


@time_machine.travel(NOW, tick=False)
def test_lead_added_for_a_colleague_counts_for_both_without_double_counting(
    client, boss, asha, babul
):
    client.force_login(boss)
    for_asha = make_lead(asha, at(2))
    LeadStageChange.objects.create(
        lead=for_asha, to_stage="NEW", changed_by=babul, reason="CREATED"
    )
    own = make_lead(asha, at(3))
    LeadStageChange.objects.create(lead=own, to_stage="NEW", changed_by=asha, reason="CREATED")
    make_lead(asha, at(4), source_id="WHATSAPP")  # assigned by the rules

    rows = {r.user: r for r in build(boss, NOV).staff}
    a, b = rows[asha], rows[babul]

    assert (a.assigned, a.added, a.total) == (2, 1, 3)
    assert (b.assigned, b.added, b.total) == (0, 1, 1)
    for row in (a, b):
        for figure in ("total", "assigned", "added"):
            assert count_at(client, row.urls[figure]) == getattr(row, figure), (row.user, figure)
    chips = dict(
        client.get(f"/leads/?assigned_to={asha.pk}&staff={babul.pk}").context["active_filters"]
    )
    assert {"Assigned to Asha", "Leads of Babul"} <= set(chips)
