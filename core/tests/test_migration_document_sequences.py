"""Data migration core 0008: one number counter per document type and year, before branches go."""

import datetime as dt

import pytest

from core.tests.migration_helpers import latest, migrate

BEFORE = [("core", "0007_seed_countries")]
AFTER = [("core", "0008_merge_document_sequences")]


@pytest.mark.django_db(transaction=True)
def test_the_highest_counter_per_type_and_year_stays():
    back_to = latest("core")
    try:
        apps = migrate(BEFORE)
        Branch = apps.get_model("company", "Branch")
        dhk = Branch.objects.create(name="Dhaka", code="DHK")
        ctg = Branch.objects.create(name="Chattogram", code="CTG")
        Sequence = apps.get_model("core", "DocumentSequence")
        for doc_type, branch, year, last in [
            ("INVOICE", dhk, 2026, 5),
            ("INVOICE", ctg, 2026, 9),
            ("INVOICE", dhk, 2025, 40),
            ("RECEIPT", ctg, 2026, 3),
        ]:
            Sequence.objects.create(doc_type=doc_type, branch=branch, year=year, last_number=last)

        apps = migrate(AFTER)
        Sequence = apps.get_model("core", "DocumentSequence")
        left = set(Sequence.objects.values_list("doc_type", "year", "last_number"))
        assert left == {("INVOICE", 2026, 9), ("INVOICE", 2025, 40), ("RECEIPT", 2026, 3)}
    finally:
        migrate(back_to)

    from core.services import next_document_number

    assert next_document_number("INVOICE", dt.date(2026, 12, 1)) == "INV-2026-00010"
