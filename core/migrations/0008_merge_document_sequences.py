"""Data: one number counter per document type and year, before the branch column goes.

Branches are removed, so counters are no longer kept per branch. For each document type and
year the counter with the highest number stays, so the next number continues after every number
already issued; the others are deleted. Issued numbers (INV-DHK-2026-00031) are never changed and
cannot clash with the new format (INV-2026-00032).
"""

from typing import Any

from django.db import migrations


def merge_sequences(apps: Any, schema_editor: Any) -> None:
    """Keep the highest counter per (doc_type, year); delete the rest."""
    DocumentSequence = apps.get_model("core", "DocumentSequence")
    seen: set[tuple[str, int]] = set()
    for sequence in DocumentSequence.objects.order_by("doc_type", "year", "-last_number", "pk"):
        key = (sequence.doc_type, sequence.year)
        if key in seen:
            sequence.delete()
        else:
            seen.add(key)


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0007_seed_countries"),
    ]

    # Not reversible in a useful way: the deleted counters' branches are gone.
    operations = [
        migrations.RunPython(merge_sequences, migrations.RunPython.noop),
    ]
