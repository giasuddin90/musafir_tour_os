"""CRM report: period totals, team performance, pipeline, channels, services, loss reasons, page."""

import datetime as dt
from decimal import Decimal

import pytest
import time_machine

from core.constants import DataLevel, Module
from crm.constants import LeadService
from crm.models import FollowUp, Lead, LeadSource, LeadStageChange, LossReason
from crm.reports import ReportFilters, build, format_minutes
from sales.tests.conftest import customer, seller  # noqa: F401

pytestmark = pytest.mark.django_db
DHAKA = dt.timezone(dt.timedelta(hours=6))
# Tuesday 24 Nov 2026, 10:00 in Dhaka: the report period is November, the one before October.
NOW = dt.datetime(2026, 11, 24, 10, 0, tzinfo=DHAKA)
NOV = ReportFilters(dt.date(2026, 11, 1), dt.date(2026, 11, 30))
BOSS_PERMS = ["crm.view_lead", "crm.assign_lead"]
SELLER_PERMS = ["crm.view_lead", "crm.change_lead"]


def at(day: int, month: int = 11, hour: int = 10, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, month, day, hour, minute, tzinfo=DHAKA)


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
def price(db):
    return LossReason.objects.create(name="Price too high")


def make_lead(owner, created, **extra):
    """A lead created at `created`; `extra` sets stage, closed_at, source, service and so on."""
    values = {"contact_name": "Rahim", "source_id": "PHONE", "service": "VISA"}
    values.update(extra)
    return Lead.objects.create(owner=owner, created_at=created, **values)


def won(owner, created, closed, **extra):
    return make_lead(owner, created, stage="WON", closed_at=closed, **extra)


def lost(owner, created, closed, reason, **extra):
    return make_lead(owner, created, stage="LOST", closed_at=closed, loss_reason=reason, **extra)


def row_for(report, user):
    return next(r for r in report.staff if r.user == user)


# --------------------------------------------------------------------------- helpers


@pytest.mark.parametrize(
    ("minutes", "text"),
    [
        (None, "—"),
        (0, "0 min"),
        (12.4, "12 min"),
        (60, "1 h"),
        (125, "2 h 5 min"),
        (60 * 24, "1 d"),
        (60 * 27 + 10, "1 d 3 h"),
    ],
)
def test_format_minutes(minutes, text):
    assert format_minutes(minutes) == text


# --------------------------------------------------------------------------- period totals


@time_machine.travel(NOW, tick=False)
def test_period_totals_compare_with_the_period_before(boss, asha, price):
    make_lead(asha, at(2))
    won(asha, at(3), at(10))
    lost(asha, at(4), at(12), price)
    won(asha, at(5, 10), at(6))  # arrived in October, won in November
    won(asha, at(6, 10), at(20, 10))  # both in October

    report = build(boss, NOV)

    assert (report.new, report.won, report.lost) == (3, 2, 1)
    assert report.win_rate == Decimal("66.7")
    assert (report.prev_new, report.prev_won) == (2, 1)
    assert report.new_change == Decimal("50.0")
    assert report.won_change == Decimal("100.0")
    assert report.prev_win_rate == Decimal("100.0")


@time_machine.travel(NOW, tick=False)
def test_empty_period_has_no_rates_or_changes(boss):
    report = build(boss, NOV)
    assert (report.new, report.won, report.lost) == (0, 0, 0)
    assert report.win_rate is None and report.new_change is None and report.won_change is None
    assert report.reply_median is None and report.replied_in_target is None
    assert report.top is None
    assert report.pipeline_total == 0


@time_machine.travel(NOW, tick=False)
def test_first_reply_median_and_share_within_target(boss, asha):
    for minutes in (10, 30, 90):
        reply = at(2) + dt.timedelta(minutes=minutes)
        make_lead(asha, at(2), source_id="WHATSAPP", first_response_at=reply)
    make_lead(asha, at(3), source_id="WHATSAPP")  # not replied yet: left out
    # Entered by staff after a call: no customer wait to measure.
    make_lead(asha, at(3), first_response_at=at(9))

    report = build(boss, NOV)

    assert report.reply_median == 30
    assert report.target_minutes == 30
    assert report.replied_in_target == Decimal("66.7")
    assert row_for(report, asha).reply_median == 30


@time_machine.travel(NOW, tick=False)
def test_right_now_figures(boss, asha, price):
    replied = make_lead(asha, at(2), stage="CONTACTED", budget=Decimal("50000"))
    FollowUp.objects.create(lead=replied, assigned_to=asha, due_at=at(25))
    waiting = make_lead(asha, at(23), budget=Decimal("20000"))
    FollowUp.objects.create(lead=waiting, assigned_to=asha, due_at=at(23))  # overdue
    make_lead(None, at(24, hour=9), source_id="WHATSAPP")  # unassigned, not replied
    lost(asha, at(1), at(2), price)  # closed: not in the pipeline

    report = build(boss, NOV)

    assert report.pipeline_total == 3
    assert report.pipeline_budget == Decimal("70000.00")
    assert report.unassigned == 1
    assert report.not_replied == 2
    assert report.overdue == 1
    assert report.no_next_step == 1


# --------------------------------------------------------------------------- team table


@time_machine.travel(NOW, tick=False)
def test_staff_rows_measure_each_person(boss, asha, babul, price):
    added = make_lead(asha, at(2), stage="CONTACTED")
    LeadStageChange.objects.create(lead=added, to_stage="NEW", changed_by=asha, reason="CREATED")
    make_lead(asha, at(3), source_id="WHATSAPP")
    won(asha, at(4), at(9))
    won(asha, at(5), at(11))
    lost(babul, at(6), at(12), price)
    FollowUp.objects.create(
        lead=added, assigned_to=asha, due_at=at(8), status="DONE", completed_at=at(8)
    )
    FollowUp.objects.create(lead=added, assigned_to=asha, due_at=at(20))  # overdue
    FollowUp.objects.create(
        lead=added, assigned_to=asha, due_at=at(1), status="DONE", completed_at=at(1, 10)
    )  # done in October

    report = build(boss, NOV)
    a, b = row_for(report, asha), row_for(report, babul)

    assert (a.new, a.added, a.open, a.won, a.lost) == (4, 1, 2, 2, 0)
    assert (a.no_next_step, a.follow_ups_done, a.overdue) == (1, 1, 1)
    assert a.follow_ups_due == 3  # due 1, 8 and 20 November
    assert a.win_rate == Decimal("100.0")
    assert a.urls["won"] == (
        f"/leads/?stage=WON&closed_from=2026-11-01&closed_to=2026-11-30&owner={asha.pk}"
    )
    assert (b.new, b.won, b.lost, b.win_rate) == (1, 0, 1, Decimal("0.0"))
    assert report.staff.index(a) < report.staff.index(b)
    assert report.top == a


@time_machine.travel(NOW, tick=False)
def test_idle_staff_are_listed_and_unassigned_leads_come_last(boss, asha, babul):
    make_lead(asha, at(2))
    make_lead(None, at(3), source_id="WHATSAPP")

    report = build(boss, NOV)

    idle = row_for(report, babul)
    assert (idle.new, idle.open, idle.won) == (0, 0, 0)
    assert idle.win_rate is None
    unassigned = report.staff[-1]
    assert unassigned.user is None
    assert (unassigned.new, unassigned.open) == (1, 1)


@time_machine.travel(NOW, tick=False)
def test_former_staff_who_still_own_leads_are_listed(boss, asha):
    won(asha, at(2), at(3))
    asha.is_active = False
    asha.save(update_fields=["is_active"])

    assert row_for(build(boss, NOV), asha).won == 1


@time_machine.travel(NOW, tick=False)
def test_won_value_needs_permission_to_see_invoices(
    make_user, asha, seller, customer  # noqa: F811
):
    from sales.tests.factories import make_invoice, visa_line

    lead = won(asha, at(2), at(10), customer=customer)
    make_invoice(customer, seller, [visa_line("3000")], lead=lead)
    levels = {Module.CRM: DataLevel.COMPANY, Module.SALES: DataLevel.COMPANY}
    with_sales = make_user(perms=BOSS_PERMS + ["sales.view_invoice"], levels=levels)
    without = make_user(perms=BOSS_PERMS, levels=levels)

    report = build(with_sales, NOV)
    assert report.show_value is True
    assert row_for(report, asha).won_value == Decimal("3000.00")
    assert report.won_value == Decimal("3000.00")

    report = build(without, NOV)
    assert report.show_value is False
    assert row_for(report, asha).won_value is None


# --------------------------------------------------------------------------- scope and filters


@time_machine.travel(NOW, tick=False)
def test_team_manager_sees_only_the_team(make_user):
    manager = make_user(perms=BOSS_PERMS, levels={Module.CRM: DataLevel.TEAM}, name="Manager")
    mine = make_user(perms=SELLER_PERMS, reports_to=manager, name="Team member")
    other = make_user(perms=SELLER_PERMS, name="Other team")
    make_lead(mine, at(2))
    make_lead(other, at(2))

    report = build(manager, NOV)

    assert report.new == 1
    users = {r.user for r in report.staff}
    assert mine in users and other not in users


@time_machine.travel(NOW, tick=False)
def test_service_and_channel_filters(boss, asha):
    make_lead(asha, at(2), service="VISA", source_id="PHONE")
    make_lead(asha, at(2), service="TOUR", source_id="PHONE")
    make_lead(asha, at(2), service="VISA", source_id="WHATSAPP")

    assert build(boss, NOV).new == 3
    assert build(boss, ReportFilters(NOV.start, NOV.end, service="TOUR")).new == 1
    assert build(boss, ReportFilters(NOV.start, NOV.end, source="WHATSAPP")).new == 1


# --------------------------------------------------------------------------- breakdowns


@time_machine.travel(NOW, tick=False)
def test_pipeline_counts_open_stages_and_stale_leads(boss, asha):
    old = make_lead(asha, at(1), stage="OFFER_SENT", score="HOT", budget=Decimal("90000"))
    fresh = make_lead(asha, at(1), stage="OFFER_SENT", score="WARM")
    LeadStageChange.objects.create(
        lead=fresh, from_stage="QUALIFIED", to_stage="OFFER_SENT", created_at=at(20)
    )
    LeadStageChange.objects.create(
        lead=old, from_stage="QUALIFIED", to_stage="OFFER_SENT", created_at=at(2)
    )
    make_lead(asha, at(23))

    report = build(boss, NOV)
    stages = {s.stage: s for s in report.pipeline}

    assert [s.stage for s in report.pipeline][:2] == ["NEW", "CONTACTED"]
    assert (stages["OFFER_SENT"].count, stages["OFFER_SENT"].stale) == (2, 1)
    assert stages["OFFER_SENT"].budget == Decimal("90000.00")
    assert (stages["NEW"].count, stages["NEW"].stale) == (1, 0)
    assert stages["CONTACTED"].count == 0
    assert stages["OFFER_SENT"].url == "/leads/?stage=OFFER_SENT"
    assert report.scores == {"HOT": 1, "WARM": 1, "COLD": 0, "": 1}


@time_machine.travel(NOW, tick=False)
def test_channels_services_and_loss_reasons(boss, asha, price):
    no_reply = LossReason.objects.create(name="No response")
    won(asha, at(2), at(3), source_id="WHATSAPP", service="TOUR")
    lost(asha, at(2), at(4), price, source_id="WHATSAPP", service="VISA")
    lost(asha, at(2), at(5), price, source_id="PHONE", service="VISA")
    lost(asha, at(2), at(6), no_reply, source_id="PHONE", service="VISA")
    LeadSource.objects.create(code="OLD_FAIR", name="Old fair", is_active=False)

    report = build(boss, NOV)

    channels = {c.key: c for c in report.channels}
    assert (channels["WHATSAPP"].new, channels["WHATSAPP"].won) == (2, 1)
    assert channels["WHATSAPP"].win_rate == Decimal("50.0")
    assert channels["PHONE"].win_rate == Decimal("0.0")
    assert report.channels[0].key == "WHATSAPP"
    assert channels["PHONE"].urls["lost"] == (
        "/leads/?source=PHONE&stage=LOST&closed_from=2026-11-01&closed_to=2026-11-30"
    )
    # Every active source is listed, the quiet ones after the busy ones; switched-off ones are not.
    assert set(channels) == set(
        LeadSource.objects.filter(is_active=True).values_list("code", flat=True)
    )
    assert [c.is_quiet for c in report.channels][:2] == [False, False]
    assert all(c.is_quiet for c in report.channels[2:])
    services = {s.key: s for s in report.services}
    assert (services["VISA"].new, services["VISA"].lost) == (3, 3)
    assert services["TOUR"].label == "Tour package"
    # Every service is listed, the quiet ones (nothing arrived or closed) after the busy ones.
    assert set(services) == set(LeadService.values)
    quiet = [s.is_quiet for s in report.services]
    assert quiet == sorted(quiet) and services["HOTEL"].is_quiet
    assert (services["HOTEL"].new, services["HOTEL"].win_rate) == (0, None)
    assert [(r.reason, r.count, r.share) for r in report.reasons] == [
        ("Price too high", 2, Decimal("66.7")),
        ("No response", 1, Decimal("33.3")),
    ]


# --------------------------------------------------------------------------- page


@time_machine.travel(NOW, tick=False)
def test_employee_report_shows_the_team_table_without_tiles(client, boss, asha):
    won(asha, at(2), at(3))
    client.force_login(boss)

    response = client.get("/crm/report/employees/")

    assert response.status_code == 200
    assert "crm/report_employees.html" in [t.name for t in response.templates]
    assert response.context["report"].won == 1
    html = response.content.decode()
    assert "Asha" in html and "Team performance" in html
    assert "mf-stat" not in html.split("<main")[1]  # no summary tiles
    assert "Pipeline now" not in html
    head = html.split('id="crr-team"')[1].split("</thead>")[0]
    columns = [c.split("</th>")[0] for c in head.split('<th scope="col"')[1:]]
    assert [c.split(">", 1)[1] for c in columns] == [
        "Salesperson",
        "Total leads",
        "Assigned to them",
        "Added by them",
        "Won",
        "Lost",
        "Win rate",
        "Follow-ups due",
        "Follow-ups done",
        "Follow-ups overdue",
    ]


@time_machine.travel(NOW, tick=False)
def test_lead_report_shows_pipeline_losses_channels_and_services(client, boss, asha, price):
    lost(asha, at(2), at(3), price)
    make_lead(asha, at(4))
    client.force_login(boss)

    response = client.get("/crm/report/leads/")

    assert response.status_code == 200
    assert "crm/report_leads.html" in [t.name for t in response.templates]
    report = response.context["report"]
    assert (report.lost, report.pipeline_total) == (1, 1)
    assert report.staff == []  # the team rows are the employee report's
    html = response.content.decode()
    assert all(t in html for t in ("Pipeline now", "Why leads were lost", "Channels", "Services"))
    assert "Price too high" in html
    # Pipeline, then services and channels side by side, then loss reasons.
    ids = ("crr-pipe", "crr-services", "crr-channels", "crr-loss")
    order = [html.index(f'id="{i}"') for i in ids]
    assert order == sorted(order)
    quiet_sources = LeadSource.objects.filter(is_active=True).count() - 1
    assert html.count('class="crm-report__quiet"') == len(LeadService.values) - 1 + quiet_sources
    assert "mf-stat" not in html.split("<main")[1]
    assert "Team performance" not in html


def test_report_root_opens_the_employee_report_with_its_filters(client, boss):
    client.force_login(boss)
    assert client.get("/crm/report/")["Location"] == "/crm/report/employees/"
    response = client.get("/crm/report/?service=TOUR")
    assert response["Location"] == "/crm/report/employees/?service=TOUR"


def test_sidebar_folds_both_reports_under_crm_report(client, boss):
    client.force_login(boss)
    html = client.get("/crm/report/leads/").content.decode()

    tree = html.split('<details class="app-nav__tree"')[1].split("</details>")[0]
    assert tree.startswith(" open>")  # open while on one of its pages
    assert "app-nav__link--open" in tree
    sub = tree.split('class="app-nav__sub"')[1]
    assert 'href="/crm/report/employees/"' in sub and "Employee report" in sub
    assert 'app-nav__sublink--active" href="/crm/report/leads/" aria-current="page"' in sub

    # Elsewhere it starts folded.
    html = client.get("/leads/").content.decode()
    tree = html.split('<details class="app-nav__tree"')[1].split("</details>")[0]
    assert tree.startswith(">") and "app-nav__link--open" not in tree


def test_report_filters_offer_clear_once_applied(client, boss):
    client.force_login(boss)
    # The same tinted "Clear all" button as the vendor pages, beside Show.
    clear = (
        '<a class="btn btn-soft-primary" href="/crm/report/employees/">'
        '<i class="bi bi-x-lg" aria-hidden="true"></i> Clear all</a>'
    )
    assert clear not in client.get("/crm/report/employees/").content.decode()
    assert clear in client.get("/crm/report/employees/?service=TOUR").content.decode()


@time_machine.travel(NOW, tick=False)
def test_page_reads_dates_and_filters_from_the_query(client, boss, asha):
    make_lead(asha, at(2, 10), service="TOUR")
    client.force_login(boss)

    response = client.get(
        "/crm/report/employees/?start=2026-10-01&end=2026-10-31&service=TOUR&source=PHONE"
    )

    f = response.context["report"].filters
    assert (f.start, f.end, f.service, f.source) == (
        dt.date(2026, 10, 1),
        dt.date(2026, 10, 31),
        "TOUR",
        "PHONE",
    )
    assert response.context["report"].new == 1


@time_machine.travel(NOW, tick=False)
def test_page_ignores_bad_filters_and_swaps_reversed_dates(client, boss):
    client.force_login(boss)

    response = client.get(
        "/crm/report/leads/?start=2026-11-30&end=2026-11-01&service=NOPE&source=NOPE"
    )

    f = response.context["report"].filters
    assert (f.start, f.end) == (dt.date(2026, 11, 1), dt.date(2026, 11, 30))
    assert (f.service, f.source) == ("", "")

    f = client.get("/crm/report/leads/?start=2026-13-45").context["report"].filters
    assert f.start == dt.date(2026, 11, 1)


@time_machine.travel(NOW, tick=False)
def test_page_defaults_to_this_month(client, boss):
    client.force_login(boss)
    f = client.get("/crm/report/employees/").context["report"].filters
    assert (f.start, f.end) == (dt.date(2026, 11, 1), dt.date(2026, 11, 30))


def test_staff_without_assign_permission_get_404(client, asha):
    client.force_login(asha)
    for url in ("/crm/report/", "/crm/report/employees/", "/crm/report/leads/"):
        assert client.get(url).status_code == 404
    assert 'href="/crm/report/"' not in client.get("/leads/").content.decode()


def test_signed_out_visitors_go_to_sign_in(client):
    for url in ("/crm/report/", "/crm/report/employees/", "/crm/report/leads/"):
        response = client.get(url)
        assert response.status_code == 302 and "/sign-in/" in response["Location"]


# --------------------------------------------------------------------------- charts


def chart_rows(chart):
    return [(r.label, [(p.key, p.value, p.x, p.width) for p in r.parts]) for r in chart]


@time_machine.travel(NOW, tick=False)
def test_outcome_chart_splits_wins_and_losses_on_one_scale(boss, asha, babul, price):
    won(asha, at(2), at(3))
    won(asha, at(2), at(4))
    lost(asha, at(2), at(5), price)
    lost(babul, at(2), at(6), price)
    make_lead(None, at(3), source_id="WHATSAPP")  # nobody's: no bar

    chart = build(boss, NOV).outcome_chart

    assert chart_rows(chart) == [
        ("Asha", [("won", 2, "0.00", "66.67"), ("lost", 1, "66.67", "33.33")]),
        ("Babul", [("won", 0, "0.00", "0.00"), ("lost", 1, "0.00", "33.33")]),
    ]
    assert chart[0].rate == Decimal("66.7")
    assert chart[0].total == 3


@time_machine.travel(NOW, tick=False)
def test_chart_data_feeds_the_chart_script(boss, asha, babul, price):
    won(asha, at(2), at(3))
    won(asha, at(2), at(4))
    lost(babul, at(2), at(6), price)

    report = build(boss, NOV)

    assert report.outcome_chart_data == {
        "labels": ["Asha", "Babul"],
        "series": [
            {"key": "won", "label": "Won", "values": [2, 0]},
            {"key": "lost", "label": "Lost", "values": [0, 1]},
        ],
        "rates": ["100.0", "0.0"],
        "rateLabel": "Win rate",
    }
    assert report.workload_pie_data == {
        "kind": "pie",
        "labels": ["Asha", "Babul"],
        "values": [2, 1],
        "shares": ["66.7", "33.3"],
        "total": 3,
        "rest": False,
    }


@time_machine.travel(NOW, tick=False)
def test_workload_chart_lists_busiest_first_and_skips_idle_staff(boss, asha, babul):
    added = make_lead(asha, at(2))
    LeadStageChange.objects.create(lead=added, to_stage="NEW", changed_by=asha, reason="CREATED")
    make_lead(babul, at(3), source_id="WHATSAPP")
    make_lead(babul, at(4), source_id="WHATSAPP")
    make_lead(babul, at(5), source_id="WHATSAPP")

    chart = build(boss, NOV).workload_chart

    assert chart_rows(chart) == [
        ("Babul", [("assigned", 3, "0.00", "100.00"), ("added", 0, "100.00", "0.00")]),
        ("Asha", [("assigned", 0, "0.00", "0.00"), ("added", 1, "0.00", "33.33")]),
    ]


def test_charts_are_empty_without_leads(boss):
    report = build(boss, NOV)
    assert report.outcome_chart == [] and report.workload_chart == []


@time_machine.travel(NOW, tick=False)
def test_employee_report_draws_the_charts_with_a_text_version(client, boss, asha, babul, price):
    won(asha, at(2), at(3))
    lost(babul, at(2), at(4), price)
    client.force_login(boss)

    html = client.get("/crm/report/employees/").content.decode()

    chart = html.split('id="crr-outcomes"')[1].split("</section>")[0]
    assert '<svg class="crm-chart__bar"' in chart and 'aria-hidden="true"' in chart
    assert 'class="crm-chart__won" x="0.00" width="100.00"' in chart
    assert "1 won · 0 lost" in chart and "100.0%" in chart
    assert "0 won · 1 lost" in chart
    assert "Leads per salesperson" in html
    assert 'data-module="crm-chart"' in chart and 'id="crr-outcomes-data"' in chart
    assert html.index('id="crr-outcomes"') < html.index('id="crr-team"')


def test_employee_report_charts_say_when_there_is_nothing_to_draw(client, boss):
    client.force_login(boss)

    html = client.get("/crm/report/employees/").content.decode()

    assert "No leads won or lost in this period." in html
    assert "No leads arrived in this period." in html
    assert "crm-chart__bar" not in html


@time_machine.travel(NOW, tick=False)
def test_lead_report_chart_data(boss, asha, price):
    won(asha, at(2), at(3), source_id="WHATSAPP", service="TOUR")
    lost(asha, at(2), at(4), price, source_id="PHONE", service="VISA")
    lost(asha, at(2), at(5), price, source_id="PHONE", service="VISA")
    make_lead(asha, at(6), stage="QUALIFIED")

    report = build(boss, NOV)

    pipe = report.pipeline_chart_data
    # Every open stage in pipeline order, empty ones too: the chart is the funnel.
    assert pipe["labels"] == [s.label for s in report.pipeline]
    assert pipe["series"][0]["key"] == "count"
    assert sum(pipe["series"][0]["values"]) == 1
    assert pipe["rates"] == [None] * len(report.pipeline)
    channels = report.channel_pie_data
    # New leads per channel, biggest share first; channels with none are left out.
    assert (channels["labels"], channels["values"]) == (["Phone call", "WhatsApp"], [3, 1])
    assert channels["shares"] == ["75.0", "25.0"]
    assert report.service_pie_data["labels"] == ["Visa", "Tour package"]
    assert report.reason_pie_data["labels"] == ["Price too high"]


@time_machine.travel(NOW, tick=False)
def test_lead_report_page_has_its_charts(client, boss, asha, price):
    lost(asha, at(2), at(3), price, source_id="PHONE")
    make_lead(asha, at(4))
    client.force_login(boss)

    html = client.get("/crm/report/leads/").content.decode()

    for source in ("crr-pipe-data", "crr-channels-data", "crr-services-data", "crr-loss-data"):
        assert f'data-source="{source}"' in html and f'id="{source}"' in html


def test_pie_data_groups_the_smallest_slices():
    from crm.reports import pie_data

    data = pie_data([(f"S{i}", i) for i in range(1, 9)] + [("Zero", 0)])

    assert data["labels"] == ["S8", "S7", "S6", "S5", "S4", "3 more"]
    assert data["values"] == [8, 7, 6, 5, 4, 6]
    assert data["total"] == 36 and data["rest"] is True
    assert pie_data([("A", 0)])["labels"] == []
