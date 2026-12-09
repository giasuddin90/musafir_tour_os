"""CRM seed: loss reasons; demo round-robin rules, lead sources and campaign tags."""

from __future__ import annotations

from typing import Any

from crm.models import AssignmentRule, CampaignTag, LeadSource, LossReason

LOSS_REASONS = [
    "Price",
    "Chose a competitor",
    "No response",
    "Plan cancelled",
    "Visa ineligible",
    "Other",
]


# SAMPLE lists for the demo, made up: two extra sources staff might add, and campaign tags.
DEMO_SOURCES = [("FACEBOOK_AD", "Facebook ad (sample)"), ("TRAVEL_FAIR", "Travel fair (sample)")]
DEMO_CAMPAIGN_TAGS = [
    "Umrah early bird 2027 (sample)",
    "Eid holiday packages (sample)",
    "Schengen summer visas (sample)",
    "Winter Cox's Bazar deals (sample)",
]


def ensure_demo_lists() -> tuple[dict[str, LeadSource], list[CampaignTag]]:
    """Create the missing demo sources and tags; return every source by code and the tags.

    Rows that already exist (matched by code or name) are left as they are: seeds only add.
    """
    start = LeadSource.objects.count()
    for offset, (code, name) in enumerate(DEMO_SOURCES):
        if not LeadSource.objects.filter(code=code).exists():
            LeadSource.objects.create(code=code, name=name, sort_order=start + offset)
    for order, name in enumerate(DEMO_CAMPAIGN_TAGS):
        CampaignTag.objects.get_or_create(name=name, defaults={"sort_order": order})
    sources = {s.code: s for s in LeadSource.objects.all()}
    tags = list(CampaignTag.objects.filter(name__in=DEMO_CAMPAIGN_TAGS, is_active=True))
    return sources, tags


def seed(context: dict[str, Any], stdout: Any) -> None:
    """Loss reasons always; demo assignment rule with --demo."""
    for order, name in enumerate(LOSS_REASONS):
        LossReason.objects.get_or_create(name=name, defaults={"sort_order": order})
    if not context["demo"]:
        return
    from users.models import User

    ensure_demo_lists()

    rule, created = AssignmentRule.objects.get_or_create(
        name="Visa round robin",
        defaults={"priority": 10, "service": "VISA", "strategy": "ROUND_ROBIN"},
    )
    if created:
        rule.pool.set(
            User.objects.filter(
                email__in=["exec1@musafir.test", "exec2@musafir.test", "exec3@musafir.test"]
            )
        )
    default, created = AssignmentRule.objects.get_or_create(
        name="All other leads", defaults={"priority": 100, "strategy": "ROUND_ROBIN"}
    )
    if created:
        default.pool.set(
            User.objects.filter(email__in=["exec1@musafir.test", "exec2@musafir.test"])
        )
    stdout.write("Loss reasons and demo assignment rules ready.")
