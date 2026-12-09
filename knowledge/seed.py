"""Knowledge base seed: sample articles for the demo only (no real rules ship with the system)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.contrib.auth import get_user_model
from django.utils import timezone

from core.models import Country
from knowledge.constants import ArticleKind as K
from knowledge.constants import ArticleStatus as S
from knowledge.constants import Language as L
from knowledge.models import KnowledgeArticle

# SAMPLE articles, made up for the demo: titles end in "(sample)" and the rules, fees and
# dates are invented, not real visa or airline rules. Columns: title, kind, service type,
# ISO country codes, language, status, days until it expires (None = no expiry), body.
Sample = tuple[str, str, str, list[str], str, str, int | None, str]
DEMO_ARTICLES: list[Sample] = [
    (
        "Saudi Umrah visa documents (sample)",
        K.VISA_RULE,
        "HAJJ_UMRAH",
        ["SA"],
        L.EN,
        S.PUBLISHED,
        180,
        "Passport valid for at least 6 months.\nTwo photos with a white background.\n"
        "Meningitis vaccine card.\nSample text for the demo, not a real rule.",
    ),
    (
        "Thailand tourist visa checklist (sample)",
        K.VISA_RULE,
        "VISA",
        ["TH"],
        L.EN,
        S.PUBLISHED,
        120,
        "Bank statement for the last 6 months.\nReturn flight reservation.\nHotel booking.\n"
        "Sample text for the demo.",
    ),
    (
        "Malaysia eVisa processing time (sample)",
        K.VISA_RULE,
        "VISA",
        ["MY"],
        L.EN,
        S.PUBLISHED,
        90,
        "Usually 5 working days after all documents are uploaded. Sample text for the demo.",
    ),
    (
        "Schengen visa appointment tips (sample)",
        K.VISA_RULE,
        "VISA",
        ["FR", "DE", "IT"],
        L.EN,
        S.PUBLISHED,
        60,
        "Book the appointment 6 to 8 weeks before travel.\nBring originals and copies.\n"
        "Sample text for the demo.",
    ),
    (
        "India medical visa letter (sample)",
        K.VISA_RULE,
        "MEDICAL",
        ["IN"],
        L.EN,
        S.PUBLISHED,
        None,
        "An invitation letter from the hospital is needed, with the patient's passport number "
        "and the treatment plan. Sample text for the demo.",
    ),
    (
        "Dubai visa expired note (sample)",
        K.VISA_RULE,
        "VISA",
        ["AE"],
        L.EN,
        S.PUBLISHED,
        -10,
        "This sample article has passed its valid-until date, so answers no longer use it.",
    ),
    (
        "Umrah economy package, 14 days (sample)",
        K.PACKAGE,
        "HAJJ_UMRAH",
        ["SA"],
        L.EN,
        S.PUBLISHED,
        150,
        "Return air ticket, visa, 3-star hotel in Makkah and Madinah, ground transport.\n"
        "Sample price: ৳1,50,000 per person. Made up for the demo.",
    ),
    (
        "Cox's Bazar weekend tour (sample)",
        K.PACKAGE,
        "TOUR",
        ["BD"],
        L.EN,
        S.PUBLISHED,
        None,
        "2 nights, beach hotel, breakfast, airport pick-up. Sample price ৳18,500 per person.",
    ),
    (
        "Bangkok and Pattaya 5 days (sample)",
        K.PACKAGE,
        "TOUR",
        ["TH"],
        L.EN,
        S.PUBLISHED,
        45,
        "Hotel, city tour, Coral Island trip. Sample price ৳62,000 per person.",
    ),
    (
        "Kuala Lumpur family package (sample)",
        K.PACKAGE,
        "TOUR",
        ["MY"],
        L.EN,
        S.DRAFT,
        None,
        "Draft sample package still being priced.",
    ),
    (
        "Visa service fee (sample)",
        K.FEE,
        "VISA",
        [],
        L.EN,
        S.PUBLISHED,
        None,
        "Musafir service fee on top of the embassy fee: sample ৳3,000 per application.",
    ),
    (
        "Ticket reissue charge (sample)",
        K.FEE,
        "AIR_TICKET",
        [],
        L.EN,
        S.PUBLISHED,
        None,
        "Airline change fee plus fare difference plus a sample service charge of ৳1,000.",
    ),
    (
        "Card payment charge (sample)",
        K.FEE,
        "",
        [],
        L.EN,
        S.PUBLISHED,
        None,
        "Card payments carry a sample bank charge of 2%. Bank transfer and cash have none.",
    ),
    (
        "How long does a refund take? (sample)",
        K.FAQ,
        "AIR_TICKET",
        [],
        L.EN,
        S.PUBLISHED,
        None,
        "After the airline returns the money, Musafir pays it back within 7 working days. "
        "Sample answer for the demo.",
    ),
    (
        "Can I pay in instalments? (sample)",
        K.FAQ,
        "",
        [],
        L.EN,
        S.PUBLISHED,
        None,
        "Yes for tour and Umrah packages: a deposit now and the rest before travel. Sample answer.",
    ),
    (
        "উমরাহ ভিসার কাগজপত্র (sample)",
        K.FAQ,
        "HAJJ_UMRAH",
        ["SA"],
        L.BN,
        S.PUBLISHED,
        None,
        "পাসপোর্ট, ছবি এবং টিকার কার্ড লাগবে। ডেমোর জন্য নমুনা উত্তর।",
    ),
    (
        "ভিসা কত দিনে হয়? (sample)",
        K.FAQ,
        "VISA",
        [],
        L.BN,
        S.PUBLISHED,
        None,
        "সাধারণত ৫ থেকে ১৫ কার্যদিবস, দেশের উপর নির্ভর করে। ডেমোর জন্য নমুনা উত্তর।",
    ),
    (
        "Cancellation and refund policy (sample)",
        K.POLICY,
        "",
        [],
        L.EN,
        S.PUBLISHED,
        None,
        "Service fees are not refundable. Vendor charges follow the vendor's own rules.\n"
        "Sample policy for the demo.",
    ),
    (
        "Passport handling policy (sample)",
        K.POLICY,
        "VISA",
        [],
        L.EN,
        S.PUBLISHED,
        None,
        "Passports are kept in the locked cabinet and signed out in the case checklist. "
        "Sample policy for the demo.",
    ),
    (
        "Study abroad counselling policy (sample)",
        K.POLICY,
        "STUDY",
        ["GB", "CA", "AU"],
        L.EN,
        S.DRAFT,
        None,
        "Draft sample policy for study abroad counselling.",
    ),
]


def ensure_demo_articles(articles: list[Sample] | None = None) -> int:
    """Add the sample articles that don't exist yet (by title); returns how many were new.

    Existing articles are left as staff edited them: seeds only add.
    """
    owner = get_user_model().objects.filter(email="owner@musafir.test").first()
    today = timezone.localdate()
    created = 0
    for title, kind, service, codes, language, status, days, body in articles or DEMO_ARTICLES:
        if KnowledgeArticle.all_objects.filter(title=title).exists():
            continue
        article = KnowledgeArticle.objects.create(
            title=title,
            kind=kind,
            service_type=service,
            language=language,
            status=status,
            valid_until=None if days is None else today + dt.timedelta(days=days),
            owner=owner,
            body=body,
        )
        article.countries.set(Country.objects.filter(code__in=codes))
        created += 1
    return created


def seed(context: dict[str, Any], stdout: Any) -> None:
    """Sample articles with --demo only."""
    if context.get("demo"):
        stdout.write(f"Sample knowledge articles created: {ensure_demo_articles()}")
