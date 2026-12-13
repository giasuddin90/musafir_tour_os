"""T014: gapless document numbers per doc type and year."""

import datetime as dt
import threading

import pytest
from django.db import connection, transaction

from core.services import next_document_number


@pytest.mark.django_db
def test_numbers_are_sequential_per_type_and_year():
    day = dt.date(2026, 11, 24)
    assert next_document_number("INVOICE", day) == "INV-2026-00001"
    assert next_document_number("INVOICE", day) == "INV-2026-00002"
    assert next_document_number("RECEIPT", day) == "RCP-2026-00001"
    assert next_document_number("INVOICE", dt.date(2027, 1, 1)) == "INV-2027-00001"


@pytest.mark.django_db
def test_rolled_back_number_is_reused():
    day = dt.date(2026, 11, 24)
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            next_document_number("EXPENSE", day)
            raise RuntimeError("boom")
    assert next_document_number("EXPENSE", day) == "EXP-2026-00001"


@pytest.mark.postgres
@pytest.mark.django_db(transaction=True)
def test_concurrent_transactions_get_distinct_numbers():
    if connection.vendor != "postgresql":
        pytest.skip("row locks need PostgreSQL")
    day = dt.date(2026, 11, 24)
    results: list[str] = []

    def worker() -> None:
        with transaction.atomic():
            results.append(next_document_number("INVOICE", day))
        connection.close()

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [f"INV-2026-{n:05d}" for n in range(1, 6)]
