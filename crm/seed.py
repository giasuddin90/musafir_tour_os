"""CRM seed: loss reasons; demo round-robin rule for visas."""

from __future__ import annotations

from typing import Any

from crm.models import AssignmentRule, LossReason

LOSS_REASONS = [
    "Price",
    "Chose a competitor",
    "No response",
    "Plan cancelled",
    "Visa ineligible",
    "Other",
]


def seed(context: dict[str, Any], stdout: Any) -> None:
    """Loss reasons always; demo assignment rule with --demo."""
    for order, name in enumerate(LOSS_REASONS):
        LossReason.objects.get_or_create(name=name, defaults={"sort_order": order})
    if not context["demo"]:
        return
    from users.models import User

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
