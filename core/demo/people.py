"""Demo customers and leads: enquiry → contacted → offer → won (invoice) or lost."""

from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from core.demo import data
from core.demo.context import DemoContext
from core.demo.data import DEMO_EMAIL_DOMAIN, LinePlan

WON, LOST, OPEN = "WON", "LOST", "OPEN"
STAGE_PATH = ["CONTACTED", "REQUIREMENT_COLLECTED", "OFFER_SENT", "FOLLOW_UP"]


@dataclass
class Story:
    """One enquiry and everything that follows from it."""

    service: str
    seller: Any
    pax: int
    travel_date: dt.date
    outcome: str
    lines: list[LinePlan]
    customer: Any = None
    lead: Any = None
    invoice: Any = None
    invoice_lines: list[Any] = field(default_factory=list)


def _slug(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


def new_customer(ctx: DemoContext, seller: Any) -> Any:
    """A new customer created the way the lead form does it, with identifiers nobody else has."""
    from customers.models import Customer
    from customers.services import ContactInfo, find_matches, get_or_create_from_contact

    rng = ctx.rng
    corporate = rng.random() < 0.06
    for _attempt in range(50):
        if corporate:
            name = rng.choice(data.COMPANIES)
            first, last = name.split()[0], "accounts"
        else:
            female = rng.random() < 0.4
            first = rng.choice(data.FEMALE_NAMES if female else data.MALE_NAMES)
            last = rng.choice(
                data.LAST_NAMES
                if female
                else [n for n in data.LAST_NAMES if n not in data.FEMALE_ONLY_LAST]
            )
            name = f"{first} {last}"
        phone = f"+8801{rng.choice('3456789')}{rng.randrange(10**8):08d}"
        email = f"{_slug(first)}.{_slug(last)}{len(ctx.customers) + 1}@{DEMO_EMAIL_DOMAIN}"
        passport = f"{rng.choice('ABE')}{rng.randrange(10**7, 10**8)}" if rng.random() < 0.5 else ""
        # Never touch a customer that already exists: get_or_create would link to it.
        taken = find_matches(phone=phone, email=email, passport=passport).customer_ids
        if not taken and not Customer.all_objects.filter(primary_phone=phone).exists():
            break
    else:  # pragma: no cover - 50 random collisions in a row do not happen
        raise RuntimeError("Could not find an unused demo phone number.")
    contact = ContactInfo(name=name, phone=phone, email=email, passport=passport)
    customer, created = get_or_create_from_contact(contact, seller, seller.branch)
    assert created
    customer.city = data.pick(rng, data.CITIES)
    if corporate:
        customer.customer_type = "CORPORATE"
        customer.corporate_contact_person = (
            f"{rng.choice(data.MALE_NAMES)} {rng.choice(data.LAST_NAMES)}"
        )
        customer.corporate_billing_email = email
    customer.save()
    ctx.customers.append(customer)
    ctx.counts["customers"] += 1
    return customer


def _returning_customer(ctx: DemoContext, service: str) -> Any:
    """A past demo customer without an open lead for this service, or None."""
    from crm.models import Lead

    if not ctx.customers or ctx.rng.random() > 0.25:
        return None
    customer = ctx.rng.choice(ctx.customers)
    if Lead.objects.open().filter(customer=customer, service=service).exists():
        return None
    return customer


def schedule_leads(ctx: DemoContext, on_won: Any) -> None:
    """Plan every enquiry of the period; `on_won(ctx, story)` raises the invoice."""
    rng = ctx.rng
    month = ctx.start.replace(day=1)
    while month <= ctx.end:
        last = month.replace(day=calendar.monthrange(month.year, month.month)[1])
        count = round(data.LEADS_PER_MONTH * data.SEASON[month.month] * rng.uniform(0.85, 1.15))
        for _i in range(count):
            day = month + dt.timedelta(days=rng.randrange((last - month).days + 1))
            day = ctx.workday_on_or_after(max(day, ctx.start))
            when = ctx.timeline.moment(day, rng.randint(10, 18), rng.randint(0, 59))
            seller = ctx.users[data.pick(rng, data.SELLERS)]
            service = data.pick(rng, data.SERVICES)
            low, high = data.LEAD_TIME[service]
            travel = day + dt.timedelta(days=rng.randint(low, high))
            pax = rng.choice(data.GROUP_SIZES.get(service, data.DEFAULT_GROUP))
            outcome = WON if rng.random() < 0.62 else (LOST if rng.random() < 0.8 else OPEN)
            story = Story(
                service, seller, pax, travel, outcome, data.plan_lines(rng, service, travel, pax)
            )
            ctx.timeline.at(when, seller, _create_lead(ctx, story, on_won))
        month = (last + dt.timedelta(days=1)).replace(day=1)


def _campaign_tag(ctx: DemoContext, service: str) -> Any:
    """Sometimes a campaign tag for tour, Umrah and visa leads (drawn every time, for a steady
    random sequence)."""
    roll, tag = ctx.rng.random(), ctx.rng.choice(ctx.campaign_tags) if ctx.campaign_tags else None
    if service in {"TOUR", "HAJJ_UMRAH", "VISA"} and roll < data.CAMPAIGN_SHARE:
        return tag
    return None


def _create_lead(ctx: DemoContext, story: Story, on_won: Any) -> Any:
    def action() -> None:
        from crm.services import create_manual_lead

        rng = ctx.rng
        customer = _returning_customer(ctx, story.service) or new_customer(ctx, story.seller)
        story.customer = customer
        budget = sum((line.gross for line in story.lines), Decimal("0"))
        story.lead = create_manual_lead(
            {
                "customer": customer,
                "source": ctx.sources[data.pick(rng, data.SOURCES)],
                "campaign_tag": _campaign_tag(ctx, story.service),
                "service": story.service,
                "destination": story.lines[0].description[:120],
                "travel_date": story.travel_date,
                "travellers_count": story.pax,
                "budget": data.round_to(float(budget) * rng.uniform(0.9, 1.2), 1000),
                "score": rng.choice(["HOT", "WARM", "WARM", "COLD", ""]),
                "owner": story.seller,
                "branch": story.seller.branch,
            },
            story.seller,
        )
        ctx.counts["leads"] += 1
        stages = STAGE_PATH[: rng.randint(1, len(STAGE_PATH))]
        if story.outcome == OPEN:
            stages = stages[: rng.randint(0, len(stages))]
        _next_stage(ctx, story, stages, on_won)

    return action


def _next_stage(ctx: DemoContext, story: Story, stages: list[str], on_won: Any) -> None:
    """Move the lead one stage on, then the next, then close it."""
    if stages:
        stage, rest = stages[0], stages[1:]

        def move() -> None:
            from crm.services import move_stage

            story.lead = move_stage(story.lead, stage, story.seller)
            _next_stage(ctx, story, rest, on_won)

        ctx.timeline.at(ctx.later(2, 40), story.seller, move)
    elif story.outcome == WON:
        ctx.timeline.at(ctx.later(4, 72), story.seller, lambda: on_won(ctx, story))
    elif story.outcome == LOST:

        def lose() -> None:
            from crm.services import move_stage

            reason = ctx.rng.choice(ctx.loss_reasons)
            story.lead = move_stage(story.lead, "LOST", story.seller, reason, "Did not go ahead.")

        ctx.timeline.at(ctx.later(24, 240), story.seller, lose)
