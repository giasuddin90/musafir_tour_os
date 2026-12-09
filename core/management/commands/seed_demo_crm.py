"""`python manage.py seed_demo_crm` — demo customers, leads, chats and follow-ups for the CRM screens.

Safe to run twice: it stops when the demo customers already exist. Needs `seed_release1 --demo`
first (branches, users and channel accounts).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from company.models import Branch
from crm.constants import LeadStage
from crm.models import FollowUp, Lead, LeadStageChange, LossReason
from customers.models import Customer, Traveller
from messaging.models import ChannelAccount, Conversation, Interaction
from users.models import User

MARKER = "Nasima Akter"

# name, type, phone, email, city, branch, owner, channel
CUSTOMERS = [
    (
        "Nasima Akter",
        "INDIVIDUAL",
        "01711482210",
        "nasima.a@example.com",
        "Dhaka",
        "DHK",
        "exec2",
        "WHATSAPP",
    ),
    (
        "Karim Traders Ltd",
        "CORPORATE",
        "01819220145",
        "accounts@karimtraders.example.com",
        "Dhaka",
        "DHK",
        "exec1",
        "",
    ),
    (
        "Farhana Islam",
        "INDIVIDUAL",
        "01913774501",
        "farhana.islam@example.com",
        "Sylhet",
        "DHK",
        "exec1",
        "MESSENGER",
    ),
    (
        "Tanvir Hasan",
        "INDIVIDUAL",
        "01715903322",
        "tanvir.h@example.com",
        "Dhaka",
        "DHK",
        "exec3",
        "WHATSAPP",
    ),
    (
        "Sabbir Rahman",
        "INDIVIDUAL",
        "01611250987",
        "sabbir.r@example.com",
        "Rajshahi",
        "CTG",
        "exec3",
        "",
    ),
    (
        "Arif Chowdhury",
        "INDIVIDUAL",
        "01556120433",
        "arif.c@example.com",
        "Chattogram",
        "CTG",
        "exec2",
        "WHATSAPP",
    ),
    (
        "Mahbub Alam",
        "FAMILY",
        "01730556210",
        "mahbub.alam@example.com",
        "Dhaka",
        "DHK",
        "exec1",
        "MESSENGER",
    ),
    (
        "Kamal Uddin",
        "INDIVIDUAL",
        "01822661094",
        "kamal.uddin@example.com",
        "Cumilla",
        "DHK",
        "exec2",
        "MESSENGER",
    ),
    (
        "Dr. Shirin Sultana",
        "INDIVIDUAL",
        "01977340912",
        "dr.shirin@example.com",
        "Dhaka",
        "DHK",
        "exec1",
        "",
    ),
    (
        "Northern Pharma Ltd",
        "CORPORATE",
        "01713009988",
        "travel@northernpharma.example.com",
        "Dhaka",
        "DHK",
        "exec2",
        "",
    ),
]

# customer (or None + contact), source, service, destination, days to travel, pax, budget,
# stage, score, owner, age in hours
LEADS = [
    (
        "Nasima Akter",
        "WHATSAPP",
        "HAJJ_UMRAH",
        "Makkah & Madinah",
        450,
        2,
        970000,
        "FOLLOW_UP",
        "HOT",
        "exec2",
        2,
    ),
    (
        "Mahbub Alam",
        "MESSENGER",
        "TOUR",
        "Bali, Indonesia",
        120,
        4,
        620000,
        "OFFER_SENT",
        "WARM",
        "exec1",
        5,
    ),
    (
        "Dr. Shirin Sultana",
        "PHONE",
        "MEDICAL",
        "Bangkok, Thailand",
        30,
        1,
        350000,
        "CONTACTED",
        "HOT",
        "exec1",
        26,
    ),
    (
        "Arif Chowdhury",
        "WHATSAPP",
        "AIR_TICKET",
        "Dubai (DAC–DXB)",
        14,
        1,
        48000,
        "NEW",
        "WARM",
        "exec2",
        30,
    ),
    (
        "Northern Pharma Ltd",
        "EMAIL",
        "CORPORATE",
        "Monthly billing account",
        60,
        12,
        1800000,
        "FOLLOW_UP",
        "HOT",
        "exec2",
        50,
    ),
    (
        None,
        "WALK_IN",
        "STUDY",
        "Canada, Sept 2027 intake",
        300,
        1,
        240000,
        "CONTACTED",
        "COLD",
        "exec3",
        75,
    ),
    (
        "Kamal Uddin",
        "MESSENGER",
        "VISA",
        "Schengen, business",
        45,
        1,
        35000,
        "OFFER_SENT",
        "WARM",
        "exec2",
        98,
    ),
    (None, "PHONE", "HOTEL", "Cox's Bazar, 3 nights", 21, 3, 45000, "NEW", "COLD", "exec3", 100),
    (
        "Tanvir Hasan",
        "WHATSAPP",
        "TOUR",
        "Kathmandu & Pokhara",
        75,
        2,
        180000,
        "QUALIFIED",
        "WARM",
        "exec3",
        140,
    ),
    (
        "Farhana Islam",
        "MESSENGER",
        "VISA",
        "Malaysia tourist visa",
        40,
        2,
        22000,
        "REQUIREMENT_COLLECTED",
        "",
        "exec1",
        160,
    ),
    (None, "WHATSAPP", "AIR_TICKET", "London (DAC–LHR)", 90, 2, 210000, "NEW", "", "", 3),
    (
        "Sabbir Rahman",
        "REFERRAL",
        "HAJJ_UMRAH",
        "Umrah, Ramadan",
        200,
        3,
        690000,
        "WON",
        "HOT",
        "exec3",
        400,
    ),
    (None, "INSTAGRAM", "TOUR", "Maldives honeymoon", 150, 2, 280000, "LOST", "WARM", "exec1", 500),
]

PROSPECTS = [
    ("Rehana Parvin", "01815200376"),
    ("Ishrat Jahan", "01710884312"),
    ("Tanzila Rahman", "01923456781"),
    ("Jubayer Hossain", "01611000245"),
]

# customer: [(minutes ago, direction, text, author or None)]
CHATS = {
    "Nasima Akter": [
        (2900, "INBOUND", "Hi, I want an Umrah package for 2 people in February.", None),
        (
            2860,
            "OUTBOUND",
            "Wa alaikum assalam! Our Premium package is 15 nights, with Makkah 9 and Madinah 6, "
            "hotel next to the Haram. I am sending the price offer now.",
            "exec2",
        ),
        (
            1500,
            "OUTBOUND",
            "Price offer for 2 people: ৳9,40,000. It includes visa, flights and hotels.",
            "exec2",
        ),
        (90, "INBOUND", "Assalamu alaikum. Can we get a Haram-view room?", None),
        (18, "INBOUND", "What is the extra cost for the 9 nights in Makkah?", None),
    ],
    "Tanvir Hasan": [
        (300, "INBOUND", "Hello, do you do medical visa for India?", None),
        (240, "OUTBOUND", "Yes, we do. Which hospital and city is the appointment in?", "exec3"),
        (42, "INBOUND", "Apollo, Chennai. Appointment on 12 Jan.", None),
    ],
    "Kamal Uddin": [
        (1440, "INBOUND", "Sent the invitation letter from the German company.", None),
        (1400, "OUTBOUND", "Got it, thank you. We need 6 months of bank statements too.", "exec2"),
        (65, "INBOUND", "Sent the invitation letter from the company again, please check.", None),
    ],
    "Mahbub Alam": [
        (2000, "INBOUND", "Looking for a Bali family trip, 4 people.", None),
        (
            1900,
            "OUTBOUND",
            "You sent the offer for 5 nights in Ubud and Seminyak. Shall I hold the dates?",
            "exec1",
        ),
        (330, "OUTBOUND", "Sharing the updated offer with the water villa option.", "exec1"),
    ],
    "Arif Chowdhury": [
        (3000, "INBOUND", "Need a one-way Dhaka to Dubai ticket next month.", None),
        (2950, "OUTBOUND", "Your seat on Emirates EK 583 is on hold until tomorrow 6 pm.", "exec2"),
    ],
    "Farhana Islam": [
        (5000, "INBOUND", "Malaysia visa for me and my sister. What documents?", None),
        (
            4900,
            "OUTBOUND",
            "Passport, photo with white background, bank statement and NID. You can send them here.",
            "exec1",
        ),
    ],
}


class Command(BaseCommand):
    """Demo CRM data matching the prototype screens."""

    help = "Create demo customers, leads, WhatsApp/Messenger chats and follow-ups."

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        """Create everything once."""
        if Customer.all_objects.filter(name=MARKER).exists():
            self.stdout.write("Demo CRM data already loaded.")
            return
        users = {
            u.email.split("@")[0]: u for u in User.objects.filter(email__endswith="@musafir.test")
        }
        branches = {b.code: b for b in Branch.objects.all()}
        accounts = {a.channel: a for a in ChannelAccount.objects.all()}
        if not branches or "exec1" not in users or not accounts:
            raise CommandError("Run `manage.py seed_release1 --demo` first.")
        now = timezone.now()
        customers = self._customers(users, branches)
        leads = self._leads(customers, users, branches, now)
        self._chats(customers, leads, users, accounts, now)
        self._follow_ups(leads, users, now)
        self.stdout.write(
            self.style.SUCCESS(f"Demo CRM ready: {len(customers)} customers, {len(leads)} leads.")
        )

    def _customers(self, users: dict, branches: dict) -> dict[str, Customer]:
        made = {}
        for name, kind, phone, email, city, branch, owner, _channel in CUSTOMERS:
            made[name] = Customer.objects.create(
                customer_type=kind,
                name=name,
                primary_phone=phone,
                email=email,
                city=city,
                branch=branches.get(branch) or next(iter(branches.values())),
                owner=users.get(owner),
                corporate_contact_person="Mr. Rashed Karim" if kind == "CORPORATE" else "",
            )
        Traveller.objects.create(
            customer=made["Nasima Akter"],
            full_name="Nasima Akter",
            gender="F",
            relation="SELF",
            passport_number="A04312210",
            passport_expiry_date=dt.date(2031, 3, 3),
        )
        Traveller.objects.create(
            customer=made["Nasima Akter"],
            full_name="Abdul Halim",
            gender="M",
            relation="SPOUSE",
            passport_number="A04318874",
            passport_expiry_date=dt.date(2030, 8, 19),
        )
        return made

    def _leads(
        self, customers: dict, users: dict, branches: dict, now: dt.datetime
    ) -> dict[str, Lead]:
        made = {}
        prospects = iter(PROSPECTS)
        for row in LEADS:
            name, source, service, dest, days, pax, budget, stage, score, owner, hours = row
            customer = customers.get(name) if name else None
            contact, phone = (name or "", "") if customer else next(prospects)
            created = now - dt.timedelta(hours=hours)
            lead = Lead.objects.create(
                customer=customer,
                contact_name="" if customer else contact,
                contact_phone=phone,
                source_id=source,
                service=service,
                destination=dest,
                travel_date=(now + dt.timedelta(days=days)).date(),
                travellers_count=pax,
                budget=Decimal(budget),
                stage=stage,
                score=score,
                owner=users.get(owner),
                branch=customer.branch if customer else branches["DHK"],
                assigned_at=created if owner else None,
                closed_at=now - dt.timedelta(days=2) if stage in ("WON", "LOST") else None,
                loss_reason=(
                    LossReason.objects.filter(name="Price").first() if stage == "LOST" else None
                ),
                loss_note="Found a cheaper package elsewhere." if stage == "LOST" else "",
            )
            Lead.objects.filter(pk=lead.pk).update(created_at=created)
            first = LeadStageChange.objects.create(
                lead=lead, from_stage="", to_stage=LeadStage.NEW, reason="CREATED"
            )
            LeadStageChange.objects.filter(pk=first.pk).update(created_at=created)
            if stage != LeadStage.NEW:
                moved = LeadStageChange.objects.create(
                    lead=lead, from_stage=LeadStage.NEW, to_stage=stage, changed_by=users.get(owner)
                )
                LeadStageChange.objects.filter(pk=moved.pk).update(
                    created_at=created + (now - created) / 2
                )
            made[name or contact] = lead
        return made

    def _chats(
        self, customers: dict, leads: dict, users: dict, accounts: dict, now: dt.datetime
    ) -> None:
        channels = {row[0]: row[7] for row in CUSTOMERS}
        for name, messages in CHATS.items():
            customer = customers[name]
            channel = channels[name] or "WHATSAPP"
            conversation = Conversation.objects.create(
                channel_account=accounts[channel],
                contact_external_id=(
                    "88" + "".join(c for c in customer.primary_phone if c.isdigit())[-11:]
                    if channel == "WHATSAPP"
                    else f"psid-{customer.pk.hex[:12]}"
                ),
                contact_name=name,
                customer=customer,
                branch=customer.branch,
            )
            for i, (minutes, direction, text, author) in enumerate(messages):
                Interaction.objects.create(
                    customer=customer,
                    lead=leads.get(name),
                    conversation=conversation,
                    channel=channel,
                    direction=direction,
                    message_type="TEXT",
                    author=users.get(author) if author else None,
                    body=text,
                    provider_message_id=f"demo-{conversation.pk.hex[:8]}-{i}",
                    delivery_status="READ" if direction == "OUTBOUND" else "",
                    occurred_at=now - dt.timedelta(minutes=minutes),
                )

    def _follow_ups(self, leads: dict, users: dict, now: dt.datetime) -> None:
        plan = [
            ("Nasima Akter", 3, "CALL", "Confirm Haram-view room upgrade price"),
            ("Dr. Shirin Sultana", -20, "CALL", "Call back about hospital appointment"),
            ("Northern Pharma Ltd", 26, "MEETING", "Meet finance team about monthly billing"),
            ("Mahbub Alam", -3, "WHATSAPP", "Ask if they want the water villa option"),
            ("Kamal Uddin", 48, "WHATSAPP", "Check bank statement documents"),
        ]
        for name, hours, channel, note in plan:
            lead = leads[name]
            FollowUp.objects.create(
                lead=lead,
                customer=lead.customer,
                assigned_to=lead.owner or users["exec1"],
                due_at=now + dt.timedelta(hours=hours),
                channel=channel,
                note=note,
            )
