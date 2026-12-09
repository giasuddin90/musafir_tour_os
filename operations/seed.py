"""Operations seed: standard document checklists; with --demo, cases for confirmed invoices."""

from __future__ import annotations

from typing import Any

from operations.models import ChecklistItem, ChecklistTemplate

# ISO codes of the 29 Schengen states (Bulgaria and Romania joined fully in 2025).
SCHENGEN = [
    "AT",
    "BE",
    "BG",
    "HR",
    "CZ",
    "DK",
    "EE",
    "FI",
    "FR",
    "DE",
    "GR",
    "HU",
    "IS",
    "IT",
    "LV",
    "LI",
    "LT",
    "LU",
    "MT",
    "NL",
    "NO",
    "PL",
    "PT",
    "RO",
    "SK",
    "SI",
    "ES",
    "SE",
    "CH",
]
PASSPORT = "Passport | Valid 6+ months after return, 2 blank pages"
PHOTO = "Photographs | 2 recent photos, white background"
BANK = "Bank statement | Last 6 months, sealed and signed"
NOC = "?NOC / leave letter | From employer, on letterhead"

# name, service type, country ISO codes (empty = any country), visa type, items
Checklist = tuple[str, str, list[str], str, list[str]]
CHECKLISTS: list[Checklist] = [
    (
        "Schengen tourist visa",
        "VISA",
        SCHENGEN,
        "Tourist",
        [
            "Passport | Valid 3+ months after return, 2 blank pages",
            "Photographs | 2 × 35×45 mm, white background, last 6 months",
            BANK,
            "Bank solvency certificate | Issued within the last month",
            "Flight reservation | Return, not ticketed",
            "Hotel booking | Every night of the stay",
            "Travel insurance | Schengen-wide, at least €30,000 cover",
            "Day-by-day itinerary | Signed by the applicant",
            NOC,
            "?Trade licence | For business owners, English translation",
        ],
    ),
    (
        "Schengen business visa",
        "VISA",
        SCHENGEN,
        "Business",
        [
            "Passport | Valid 3+ months after return, 2 blank pages",
            "Photographs | 2 × 35×45 mm, white background, last 6 months",
            BANK,
            "Invitation letter | From the host company or fair organiser",
            "Trade licence | Company trade licence, English translation",
            "Flight reservation | Return, not ticketed",
            "Hotel booking | Every night of the stay",
            "Travel insurance | Schengen-wide, at least €30,000 cover",
        ],
    ),
    (
        "UK standard visitor visa",
        "VISA",
        ["GB"],
        "",
        [
            PASSPORT,
            BANK,
            "Employment proof | Salary slips or trade licence",
            "?Invitation letter | If visiting family or business",
            "Accommodation details | Hotel or host address",
            NOC,
        ],
    ),
    (
        "Saudi Umrah visa",
        "VISA",
        ["SA"],
        "Umrah",
        [
            PASSPORT,
            "Photograph | White background",
            "Meningitis vaccination certificate | ACYW-135",
            "?Mahram proof | For women under 45: relation certificate",
        ],
    ),
    (
        "Tourist visa (Asia)",
        "VISA",
        ["MY", "TH", "SG", "ID", "VN", "LK", "NP", "BT"],
        "",
        [
            PASSPORT,
            PHOTO,
            BANK,
            "Flight reservation | Return",
            "Hotel booking | First nights at least",
            NOC,
        ],
    ),
    (
        "Indian medical visa",
        "VISA",
        ["IN"],
        "Medical",
        [
            PASSPORT,
            PHOTO,
            "Hospital invitation | From the treating hospital in India",
            "Medical reports | Recent reports from Bangladesh",
            BANK,
            "?Attendant passport | For each attendant",
        ],
    ),
    ("General visa", "VISA", [], "", [PASSPORT, PHOTO, BANK, NOC]),
    (
        "Hajj & Umrah package",
        "HAJJ_UMRAH",
        [],
        "",
        [
            PASSPORT,
            "Photograph | White background",
            "NID copy | Both sides",
            "Meningitis vaccination certificate | ACYW-135",
            "?Mahram proof | For women under 45",
        ],
    ),
    (
        "Medical tourism",
        "MEDICAL",
        [],
        "",
        [
            PASSPORT,
            "Medical reports | Recent reports and prescriptions",
            "Hospital appointment | Confirmation email or letter",
            "?Attendant passport | For each attendant",
        ],
    ),
    (
        "Study abroad application",
        "STUDY",
        [],
        "",
        [
            PASSPORT,
            "Academic certificates | SSC, HSC and degree with transcripts",
            "English test result | IELTS / PTE / Duolingo",
            "Statement of purpose | Signed",
            "Sponsor bank statement | Last 6 months",
            "?Recommendation letters | Two",
        ],
    ),
]


# Sample checklists for demo data: made up for trying the system, not official requirements.
DEMO_CHECKLISTS: list[Checklist] = [
    (
        "UK student visa (sample)",
        "VISA",
        ["GB"],
        "Student",
        [
            PASSPORT,
            "CAS letter | Confirmation of Acceptance for Studies from the university",
            "Academic certificates | With transcripts",
            "English test result | IELTS for UKVI or equivalent",
            "Maintenance funds | Bank statement held 28 days",
            "Tuberculosis test certificate | From an approved clinic",
            "?Sponsor letter | If a parent pays the fees",
        ],
    ),
    (
        "Malaysia tourist visa (sample)",
        "VISA",
        ["MY"],
        "Tourist",
        [
            PASSPORT,
            "Photograph | 35×50 mm, white background",
            BANK,
            "Flight reservation | Return",
            "Hotel booking | Every night of the stay",
            NOC,
        ],
    ),
    (
        "Thailand tourist visa (sample)",
        "VISA",
        ["TH"],
        "Tourist",
        [
            PASSPORT,
            PHOTO,
            "Bank statement | Last 6 months, at least ৳50,000 balance",
            "Flight reservation | Return",
            "Hotel booking | First nights at least",
            "?Visiting card | For business owners",
        ],
    ),
]


def _create(lists: list[Checklist]) -> int:
    """Create the checklists that don't exist yet (by name); existing ones stay as staff left them."""
    from core.models import Country

    created = 0
    for name, service_type, codes, visa_type, items in lists:
        template, was_created = ChecklistTemplate.objects.get_or_create(
            name=name, defaults={"service_type": service_type, "visa_type": visa_type}
        )
        if not was_created:
            continue
        created += 1
        template.countries.set(Country.objects.filter(code__in=codes))
        for position, raw in enumerate(items, start=1):
            mandatory = not raw.startswith("?")
            item_name, _sep, rule = raw.lstrip("?").partition("|")
            ChecklistItem.objects.create(
                template=template,
                position=position,
                name=item_name.strip(),
                rule=rule.strip(),
                is_mandatory=mandatory,
            )
    return created


def ensure_demo_checklists() -> int:
    """Add the sample checklists used by demo data; returns how many were new."""
    return _create(DEMO_CHECKLISTS)


def seed(context: dict[str, Any], stdout: Any) -> None:
    """Checklists always (existing ones are left as staff edited them); cases for demo invoices."""
    created = _create(CHECKLISTS)
    stdout.write(f"Document checklists created: {created}")
    if context.get("demo"):
        stdout.write(f"Sample checklists created: {ensure_demo_checklists()}")
    from operations.services import open_missing_cases

    opened = open_missing_cases()
    if opened:
        stdout.write(f"Service cases opened for confirmed invoices: {opened}")
    if context.get("demo"):
        _demo(stdout)


def _line(
    service_type: str, description: str, price: str, vendor: Any, cost: Any, details: dict
) -> dict:
    from decimal import Decimal

    return {
        "service_type": service_type,
        "description": description,
        "quantity": 1,
        "unit_price": Decimal(price),
        "discount": Decimal("0"),
        "vendor": vendor,
        "vendor_cost": Decimal(cost) if cost else None,
        "details_raw": details,
    }


def _demo(stdout: Any) -> None:
    """A few bookings and a Schengen case, made through the real sales services (once)."""
    import datetime as dt

    from django.utils import timezone

    from customers.models import Customer
    from operations import services
    from operations.models import ServiceCase
    from sales.services import confirm_invoice, save_draft
    from users.models import User
    from vendors.models import Vendor

    if ServiceCase.objects.exists():
        return
    seller = User.objects.filter(email="exec1@musafir.test").first()
    ops = User.objects.filter(email="operations@musafir.test").first() or seller
    customer = Customer.objects.filter(owner=seller).first() if seller else None
    vendor = Vendor.objects.filter(vendor_type="CONSOLIDATOR").first()
    if seller is None or customer is None:
        return
    tz = timezone.get_current_timezone()
    now = timezone.localtime()
    today = now.date()

    def at(days: int, hour: int, minute: int = 0) -> dt.datetime:
        return dt.datetime.combine(
            today + dt.timedelta(days=days), dt.time(hour, minute), tzinfo=tz
        )

    tickets = [
        # route, airline, price, cost, pnr, ticket, time limit (h from now), flights
        (
            "DAC-DXB",
            "Emirates",
            "48000",
            "44200",
            "7QX2LM",
            "",
            6,
            [("DAC", "DXB", "EK583", 8, 10, 15, 13, 40)],
        ),
        (
            "DAC-MAA-DAC",
            "US-Bangla",
            "46000",
            "41600",
            "ZX5L0A",
            "",
            26,
            [
                ("DAC", "MAA", "BS217", 11, 15, 30, 17, 55),
                ("MAA", "DAC", "BS218", 25, 19, 5, 23, 10),
            ],
        ),
        (
            "DAC-KUL",
            "Malaysia Airlines",
            "38400",
            "35100",
            "K4P9ZD",
            "232-2418806614",
            None,
            [("DAC", "KUL", "MH197", 7, 0, 50, 7, 5)],
        ),
        (
            "DAC-SIN-DAC",
            "Singapore Airlines",
            "185000",
            "170400",
            "8HTR2W",
            "618-2418790021",
            None,
            [("DAC", "SIN", "SQ447", 4, 13, 25, 19, 45), ("SIN", "DAC", "SQ446", 8, 8, 30, 10, 30)],
        ),
    ]
    for route, airline, price, cost, pnr, ticket, limit, flights in tickets:
        details = {"airline": airline, "route": route, "pnr": pnr}
        if ticket:
            details["ticket_no"] = ticket
        invoice = save_draft(
            {
                "customer": customer,
                "lines": [_line("AIR_TICKET", f"Air ticket {route}", price, vendor, cost, details)],
            },
            seller,
        )
        invoice, _payment = confirm_invoice(invoice, seller)
        case = ServiceCase.objects.get(invoice_line__invoice=invoice)
        if limit:
            services.set_booking_details(case, pnr, now + dt.timedelta(hours=limit), seller)
        for origin, dest, flight, days, h1, m1, h2, m2 in flights:
            services.add_segment(
                case,
                {
                    "origin": origin,
                    "destination": dest,
                    "flight_no": flight,
                    "departs_at": at(days, h1, m1),
                    "arrives_at": at(days, h2, m2),
                },
                seller,
            )
    visa = save_draft(
        {
            "customer": customer,
            "lines": [
                _line(
                    "VISA",
                    "Schengen business visa",
                    "35000",
                    None,
                    None,
                    {"country": "Germany", "visa_type": "Business"},
                )
            ],
        },
        seller,
    )
    visa, _payment = confirm_invoice(visa, seller)
    case = ServiceCase.objects.get(invoice_line__invoice=visa)
    services.update_case(
        case,
        {
            "assigned_to": ops,
            "submit_at": "VFS Global, Gulshan",
            "appointment_at": at(8, 10, 30),
            "travel_date": today + dt.timedelta(days=55),
        },
        seller,
    )
    for _step in range(2):
        services.advance(case, ops)
    for document in case.documents.all()[:6]:
        services.set_verified(document, True, ops)
    services.create_task(
        {
            "title": "Collect travel insurance and hotel booking",
            "due_at": at(1, 17),
            "assigned_to": ops,
            "case": case,
        },
        seller,
    )
    # One sample booking of each voucher service, with a made-up confirmation number.
    stays = [
        (
            "HOTEL",
            "Hotel booking (sample)",
            "19500",
            {
                "hotel": "Seagull Bay Resort (sample)",
                "city": "Cox's Bazar",
                "check_in": (today + dt.timedelta(days=12)).isoformat(),
                "check_out": (today + dt.timedelta(days=15)).isoformat(),
                "rooms": "1",
            },
        ),
        (
            "TOUR",
            "Tour package (sample)",
            "62000",
            {
                "package": "Bangkok & Pattaya, 5 nights (sample)",
                "start_date": (today + dt.timedelta(days=30)).isoformat(),
                "end_date": (today + dt.timedelta(days=35)).isoformat(),
            },
        ),
        (
            "HAJJ_UMRAH",
            "Umrah package (sample)",
            "185000",
            {
                "package": "Umrah 14 days (sample)",
                "start_date": (today + dt.timedelta(days=60)).isoformat(),
                "end_date": (today + dt.timedelta(days=74)).isoformat(),
            },
        ),
    ]
    for number, (service, description, price, details) in enumerate(stays, start=1041):
        invoice = save_draft(
            {
                "customer": customer,
                "lines": [_line(service, description, price, None, None, details)],
            },
            seller,
        )
        invoice, _payment = confirm_invoice(invoice, seller)
        case = ServiceCase.objects.get(invoice_line__invoice=invoice)
        services.update_case(case, {"reference": f"SAMPLE-CONF-{number}"}, seller)
    stdout.write("Demo bookings, a Schengen visa case and sample vouchers ready.")
