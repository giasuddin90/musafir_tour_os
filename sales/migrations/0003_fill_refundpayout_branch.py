"""Data migration: give every refund note the branch that numbered it.

The branch code is the second part of the number (`RFN-CTG-2026-00001`, see
`core.services.next_document_number`); when it does not match a branch, the customer's branch
is used. Reversing clears the column again (the schema migration before this one then drops it).
"""

from typing import Any

from django.db import migrations


def fill_branch(apps: Any, schema_editor: Any) -> None:
    """Set `branch` on every refund payout that has none."""
    Branch = apps.get_model("company", "Branch")
    Payout = apps.get_model("sales", "CustomerRefundPayout")
    by_code = {b.code: b.pk for b in Branch._base_manager.all()}
    for payout in Payout._base_manager.filter(branch__isnull=True).select_related("customer"):
        parts = payout.number.split("-")
        code = parts[1] if len(parts) > 1 else ""
        payout.branch_id = by_code.get(code, payout.customer.branch_id)
        payout.save(update_fields=["branch"])


def clear_branch(apps: Any, schema_editor: Any) -> None:
    """Undo: the column goes back to empty."""
    apps.get_model("sales", "CustomerRefundPayout")._base_manager.update(branch=None)


class Migration(migrations.Migration):
    """Fill `CustomerRefundPayout.branch`."""

    dependencies = [
        ("company", "0003_alter_messagetemplate_key"),
        ("sales", "0002_refundpayout_branch"),
    ]

    operations = [migrations.RunPython(fill_branch, clear_branch)]
