"""Fixed word lists and price books for the demo data (Bangladeshi names, BDT prices)."""

from __future__ import annotations

import datetime as dt
import random
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from core.constants import ServiceType

# Every demo customer has an address at this reserved (never delivered) domain. It is also how
# the command knows the demo data is already loaded.
DEMO_EMAIL_DOMAIN = "demo.musafir.test"

MALE_NAMES = [
    "Abdul",
    "Rakib",
    "Sabbir",
    "Tanvir",
    "Arif",
    "Mahbub",
    "Kamal",
    "Jahid",
    "Nazmul",
    "Rashed",
    "Imran",
    "Shakil",
    "Faisal",
    "Habib",
    "Mizanur",
    "Rafiq",
    "Sohel",
    "Masud",
    "Anisur",
    "Rezaul",
    "Shahin",
    "Touhid",
    "Monir",
    "Saiful",
    "Asif",
    "Fahim",
    "Nayeem",
    "Rubel",
    "Zahid",
    "Mehedi",
]
FEMALE_NAMES = [
    "Nasima",
    "Farhana",
    "Shirin",
    "Rehana",
    "Ishrat",
    "Tanzila",
    "Sharmin",
    "Nusrat",
    "Sadia",
    "Rumana",
    "Taslima",
    "Afroza",
    "Jannatul",
    "Mousumi",
    "Shahnaz",
    "Lamia",
    "Sumaiya",
    "Fatema",
    "Nadia",
    "Rokeya",
    "Salma",
    "Tahmina",
    "Marium",
    "Sabina",
    "Anika",
]
LAST_NAMES = [
    "Rahman",
    "Hossain",
    "Islam",
    "Ahmed",
    "Chowdhury",
    "Uddin",
    "Akter",
    "Khan",
    "Sarkar",
    "Talukder",
    "Mia",
    "Bhuiyan",
    "Siddique",
    "Karim",
    "Hasan",
    "Alam",
    "Haque",
    "Majumder",
    "Sultana",
    "Begum",
    "Kabir",
    "Mollah",
    "Patwary",
    "Mridha",
]
FEMALE_ONLY_LAST = {"Akter", "Sultana", "Begum"}
CITIES = [
    ("Dhaka", 40),
    ("Chattogram", 14),
    ("Sylhet", 9),
    ("Cumilla", 6),
    ("Narayanganj", 6),
    ("Gazipur", 6),
    ("Rajshahi", 5),
    ("Khulna", 5),
    ("Barishal", 3),
    ("Mymensingh", 3),
    ("Bogura", 2),
    ("Feni", 2),
    ("Noakhali", 2),
    ("Cox's Bazar", 2),
]
COMPANIES = [
    "Meghna Textiles Ltd",
    "Padma Pharma Ltd",
    "Karnaphuli Shipping Ltd",
    "Rupsha Foods Ltd",
    "Jamuna Steel Ltd",
    "Surma Tea Estates",
    "Teesta Software Ltd",
    "Buriganga Garments Ltd",
]

# Who sells (demo user e-mail local part) and how often.
SELLERS = [("exec1", 32), ("exec2", 32), ("exec3", 26), ("salesmanager", 10)]
SOURCES = [
    ("PHONE", 30),
    ("WALK_IN", 18),
    ("REFERRAL", 16),
    ("WEBSITE", 12),
    ("INSTAGRAM", 10),
    ("EMAIL", 8),
    ("OTHER", 6),
    ("FACEBOOK_AD", 8),
    ("TRAVEL_FAIR", 4),
]
# A share of tour, Umrah and visa leads carry one of these campaign tags.
CAMPAIGN_SHARE = 0.3
SERVICES = [
    (ServiceType.AIR_TICKET, 34),
    (ServiceType.VISA, 18),
    (ServiceType.TOUR, 15),
    (ServiceType.HOTEL, 9),
    (ServiceType.HAJJ_UMRAH, 11),
    (ServiceType.MEDICAL, 7),
    (ServiceType.STUDY, 6),
]
# Leads per month in a normal month, and how busy each calendar month is.
LEADS_PER_MONTH = 50
SEASON = {
    1: 1.3,
    2: 1.2,
    3: 1.1,
    4: 1.0,
    5: 0.9,
    6: 1.1,
    7: 0.9,
    8: 0.8,
    9: 0.9,
    10: 1.0,
    11: 1.1,
    12: 1.35,
}
# Travellers per booking: families and groups for tours and Umrah, one person for medical/study.
GROUP_SIZES: dict[str, list[int]] = {
    ServiceType.TOUR: [1, 2, 2, 3, 4, 4, 5, 6],
    ServiceType.HAJJ_UMRAH: [1, 2, 2, 3, 4, 5, 6],
    ServiceType.MEDICAL: [1],
    ServiceType.STUDY: [1],
}
DEFAULT_GROUP = [1, 1, 1, 2, 2, 3, 4]
# Days from the first enquiry to travel, per service.
LEAD_TIME: dict[str, tuple[int, int]] = {
    ServiceType.AIR_TICKET: (5, 40),
    ServiceType.VISA: (20, 60),
    ServiceType.TOUR: (20, 75),
    ServiceType.HOTEL: (7, 30),
    ServiceType.HAJJ_UMRAH: (40, 150),
    ServiceType.MEDICAL: (10, 30),
    ServiceType.STUDY: (60, 180),
}

# Demo vendors: key → (name, type, payment days). The first two come from `seed_release1 --demo`.
VENDORS = {
    "air": ("ABC Consolidator", "CONSOLIDATOR", 7),
    "umrah": ("Al-Safa Travels", "UMRAH_AGENT", 14),
    "visa": ("Gulshan Visa Services", "VISA_PARTNER", 7),
    "tour": ("Skyline Tour Operator", "TOUR_OPERATOR", 10),
    "hotel": ("Seagull Bay Resort", "HOTEL", 7),
    "medical": ("Chennai Care Partners", "HOSPITAL", 15),
    "study": ("Campus Link Education", "UNIVERSITY", 30),
}

# The demo price list (Feature Scope 002): one item per service type with a default price and
# vendor. SAMPLE prices in BDT, made up for the demo; they are not real fares or fees.
# (name, service type, default price, key in VENDORS)
SERVICE_LIST: list[tuple[str, str, Decimal, str]] = [
    ("Air ticket", ServiceType.AIR_TICKET, Decimal("45000"), "air"),
    ("Visa processing fee", ServiceType.VISA, Decimal("3000"), "visa"),
    ("Tour package", ServiceType.TOUR, Decimal("55000"), "tour"),
    ("Hotel booking", ServiceType.HOTEL, Decimal("6500"), "hotel"),
    ("Umrah package", ServiceType.HAJJ_UMRAH, Decimal("185000"), "umrah"),
    ("Medical travel package", ServiceType.MEDICAL, Decimal("35000"), "medical"),
    ("Study abroad admission", ServiceType.STUDY, Decimal("80000"), "study"),
]

AIR_ROUTES = [
    ("Emirates", "DAC–DXB", 42000, 68000),
    ("Qatar Airways", "DAC–DOH", 45000, 72000),
    ("Malaysia Airlines", "DAC–KUL", 28000, 46000),
    ("Thai Airways", "DAC–BKK", 26000, 42000),
    ("Saudia", "DAC–JED", 55000, 85000),
    ("Singapore Airlines", "DAC–SIN", 38000, 60000),
    ("Biman Bangladesh", "DAC–LHR", 95000, 145000),
    ("US-Bangla", "DAC–CCU", 9000, 15000),
    ("US-Bangla", "DAC–CXB", 5500, 9500),
    ("Novoair", "DAC–CGP", 4500, 7500),
]
VISAS = [
    ("Thailand", "Tourist", 6500, 9000),
    ("Malaysia", "Tourist", 5500, 8000),
    ("Singapore", "Tourist", 7500, 10000),
    ("United Arab Emirates", "Tourist", 14000, 19000),
    ("Germany", "Business", 16000, 24000),
    ("France", "Tourist", 15000, 22000),
    ("United Kingdom", "Visit", 26000, 34000),
    ("United Kingdom", "Student", 30000, 40000),
    ("Canada", "Visit", 20000, 28000),
    ("India", "Medical", 3000, 4500),
]
TOURS = [
    ("Kathmandu & Pokhara, 5 nights", 55000, 75000, ""),
    ("Bali, 6 nights", 88000, 115000, ""),
    ("Bangkok & Pattaya, 5 nights", 50000, 68000, "Thailand"),
    ("Maldives, 4 nights", 110000, 150000, ""),
    ("Dubai, 5 nights", 80000, 105000, "United Arab Emirates"),
    ("Istanbul & Cappadocia, 7 nights", 150000, 190000, ""),
    ("Cox's Bazar, 3 nights", 16000, 24000, ""),
    ("Sajek Valley, 2 nights", 8500, 13000, ""),
]
HOTELS = [
    ("Seagull Bay Resort", "Cox's Bazar", 8500, 13000),
    ("Tea Garden Resort", "Sreemangal", 11000, 16000),
    ("Pearl Shore Hotel", "Kuakata", 6000, 9000),
    ("Hill View Retreat", "Bandarban", 7000, 10000),
]
UMRAH = [
    ("Umrah Economy, 14 nights", 130000, 145000),
    ("Umrah Premium, 15 nights (Haram view)", 180000, 205000),
    ("Ramadan Umrah, 12 nights", 205000, 235000),
    ("Hajj package, 40 days", 640000, 720000),
]
HOSPITALS = [
    ("Chennai multispeciality hospital: appointment & medical visa", 28000, 42000),
    ("Bangkok hospital: health check-up package", 35000, 55000),
    ("Kolkata cardiac centre: consultation & visa", 18000, 26000),
]
STUDIES = [
    ("University in Malaysia", "BBA, September intake", 60000, 90000),
    ("University in the United Kingdom", "MSc, January intake", 120000, 160000),
    ("College in Canada", "Diploma, May intake", 100000, 140000),
    ("University in Australia", "Master's, February intake", 110000, 150000),
]
VENDOR_KEY: dict[str, str] = {
    ServiceType.AIR_TICKET: "air",
    ServiceType.VISA: "visa",
    ServiceType.TOUR: "tour",
    ServiceType.HOTEL: "hotel",
    ServiceType.HAJJ_UMRAH: "umrah",
    ServiceType.MEDICAL: "medical",
    ServiceType.STUDY: "study",
}
# Vendor cost as a share of the selling price (low, high).
COST_SHARE: dict[str, tuple[float, float]] = {
    ServiceType.AIR_TICKET: (0.88, 0.93),
    ServiceType.VISA: (0.60, 0.75),
    ServiceType.TOUR: (0.75, 0.85),
    ServiceType.HOTEL: (0.75, 0.85),
    ServiceType.HAJJ_UMRAH: (0.80, 0.88),
    ServiceType.MEDICAL: (0.50, 0.65),
    ServiceType.STUDY: (0.40, 0.55),
}

TASK_TITLES = [
    "Collect passport copies",
    "Check the bank statement",
    "Send the hotel voucher",
    "Book the airport pick-up",
    "Confirm the hospital appointment",
    "Print the visa application form",
    "Call the customer about the travel date",
]
REFUND_REASONS = [
    "Customer cancelled the trip",
    "Visa refused, customer asked for a refund",
    "Family emergency, travel cancelled",
    "Flight changed by the airline, customer declined",
]
LEAVE_REASONS = ["Family event", "Fever", "Wedding in the family", "Personal work", "Holiday"]

# Expenses: (category, branch code, day of month, low, high, method key, payees).
MONTHLY_EXPENSES = [
    ("Office rent", "DHK", 1, 150000, 150000, "bank", ["Gulshan Properties Ltd"]),
    ("Office rent", "CTG", 1, 55000, 55000, "bank", ["Agrabad Tower Management"]),
    ("Internet & phone", "DHK", 5, 6500, 7200, "bank", ["Link3 Broadband", "Grameenphone"]),
    ("Internet & phone", "CTG", 5, 3500, 4000, "bank", ["Link3 Broadband"]),
    ("Utilities", "DHK", 9, 14000, 19500, "bkash", ["DESCO electricity", "Titas Gas"]),
    ("Utilities", "CTG", 9, 6000, 9000, "bkash", ["BPDB electricity"]),
]
# (category, times a month, low, high, method key, payees)
RANDOM_EXPENSES = [
    ("Marketing & ads", 3, 8000, 45000, "bkash", ["Facebook ads", "Google ads", "Print flyers"]),
    ("Transport & fuel", 6, 500, 3500, "cash", ["CNG fare", "Pathao ride", "Fuel"]),
    ("Office supplies", 2, 1200, 6000, "cash", ["Stationery shop", "Printer toner"]),
    ("Staff food & entertainment", 3, 1500, 5000, "cash", ["Office lunch", "Tea and snacks"]),
    ("Repairs & maintenance", 1, 3000, 15000, "cash", ["AC servicing", "Electrician"]),
]
BANK_CHARGES = (400, 1500)


@dataclass
class LinePlan:
    """One invoice line to sell, with the vendor cost entered later by the vendor manager."""

    service_type: str
    description: str
    details: dict[str, Any]
    travel_date: dt.date | None
    quantity: int
    unit_price: Decimal
    discount: Decimal
    vendor_key: str
    vendor_cost: Decimal
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def gross(self) -> Decimal:
        """Line total before VAT."""
        return Decimal(self.quantity) * self.unit_price - self.discount


def round_to(value: float, step: int) -> Decimal:
    """Round a price to a whole `step` (BDT prices are quoted in round figures)."""
    return Decimal(int(round(value / step)) * step)


def pick(rng: random.Random, weighted: list[tuple[Any, int]]) -> Any:
    """One value from `[(value, weight), …]`."""
    values = [v for v, _w in weighted]
    weights = [w for _v, w in weighted]
    return rng.choices(values, weights=weights, k=1)[0]


def _cost(rng: random.Random, service: str, gross: Decimal) -> Decimal:
    low, high = COST_SHARE[service]
    return round_to(float(gross) * rng.uniform(low, high), 10)


def _price(rng: random.Random, low: int, high: int) -> Decimal:
    return round_to(rng.uniform(low, high), 100 if high < 20000 else 500)


def plan_lines(rng: random.Random, service: str, travel: dt.date, pax: int) -> list[LinePlan]:
    """The invoice lines of one sale of `service` for `pax` travellers."""
    lines = [_main_line(rng, service, travel, pax)]
    if service == ServiceType.TOUR and lines[0].extra.get("visa_country") and rng.random() < 0.7:
        country = lines[0].extra["visa_country"]
        price = _price(rng, 6000, 15000)
        line = LinePlan(
            ServiceType.VISA,
            f"{country} tourist visa",
            {"country": country, "visa_type": "Tourist"},
            travel,
            pax,
            price,
            Decimal("0"),
            "visa",
            Decimal("0"),
        )
        line.vendor_cost = _cost(rng, ServiceType.VISA, line.gross)
        lines.append(line)
    return lines


def _main_line(rng: random.Random, service: str, travel: dt.date, pax: int) -> LinePlan:
    extra: dict[str, Any] = {}
    quantity = pax
    if service == ServiceType.AIR_TICKET:
        airline, route, low, high = rng.choice(AIR_ROUTES)
        details: dict[str, Any] = {"airline": airline, "route": route}
        if rng.random() < 0.55:
            details["return_date"] = travel + dt.timedelta(days=rng.randint(7, 30))
        description = f"{airline} {route}{' return' if 'return_date' in details else ''}"
        price = _price(rng, low, high) * (Decimal("1.8") if "return_date" in details else 1)
    elif service == ServiceType.VISA:
        country, kind, low, high = rng.choice(VISAS)
        details = {"country": country, "visa_type": kind}
        description = f"{country} {kind.lower()} visa"
        price = _price(rng, low, high)
    elif service == ServiceType.TOUR:
        package, low, high, visa_country = rng.choice(TOURS)
        nights = int(package.split(", ")[1].split()[0])
        details = {"package": package, "start_date": travel}
        details["end_date"] = travel + dt.timedelta(days=nights)
        description = f"Tour package: {package}"
        price = _price(rng, low, high)
        extra["visa_country"] = visa_country
    elif service == ServiceType.HOTEL:
        hotel, city, low, high = rng.choice(HOTELS)
        nights, rooms = rng.randint(2, 4), max(1, (pax + 1) // 2)
        details = {"hotel": hotel, "city": city, "check_in": travel, "rooms": rooms}
        details["check_out"] = travel + dt.timedelta(days=nights)
        description = f"{hotel}, {city}: {rooms} room(s) × {nights} nights"
        quantity = rooms * nights
        price = _price(rng, low, high)
    elif service == ServiceType.HAJJ_UMRAH:
        package, low, high = rng.choice(UMRAH)
        details = {"package": package, "start_date": travel}
        description = package
        price = _price(rng, low, high)
    elif service == ServiceType.MEDICAL:
        hospital, low, high = rng.choice(HOSPITALS)
        details = {"hospital": hospital, "appointment_date": travel}
        description = hospital
        quantity = 1
        price = _price(rng, low, high)
    else:
        institution, programme, low, high = rng.choice(STUDIES)
        details = {"institution": institution, "programme": programme, "intake": programme}
        description = f"Admission & student visa: {institution}"
        quantity = 1
        price = _price(rng, low, high)
    discount = Decimal("0")
    if rng.random() < 0.15:  # within a sales executive's 5% limit
        discount = round_to(float(price * quantity) * rng.uniform(0.01, 0.04), 100)
    line = LinePlan(
        service,
        description,
        details,
        travel,
        quantity,
        price,
        discount,
        VENDOR_KEY[service],
        Decimal("0"),
        extra,
    )
    line.vendor_cost = _cost(rng, service, line.gross)
    return line
