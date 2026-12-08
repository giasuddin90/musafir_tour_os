"""`python manage.py seed_demo [--months 12] [--until YYYY-MM-DD] [--seed 42]`: demo business data.

Adds a period of realistic Bangladeshi travel-agency data to the demo company made by
`seed_release1 --demo`: leads, invoices, partial payments, reissues, refunds, vendor costs and
payments, expenses, service cases and tasks, attendance, leave, payroll, investors and a loan.

Safety:
- Only runs when someone types the command. Nothing (migrations, signals, Celery, other seed
  commands, the quality gate) calls it.
- Only adds rows, through the apps' services. Existing rows are never changed or deleted; days,
  months and periods that already have HR or investment records are skipped.
- Asks for confirmation (skip with `--no-input`), refuses when DEBUG is off unless
  `--allow-non-debug` is given, refuses unless messages go to the console, and runs in one
  transaction, so a failure leaves nothing behind.
- Runs once: a second run stops when the demo customers already exist.

The same `--seed`, `--until` and `--months` on the same starting database give the same data.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import connection, transaction
from django.utils import timezone
from django.utils.dateparse import parse_date

from core.demo import runner


def default_until(today: dt.date) -> dt.date:
    """The last day of the previous month."""
    return today.replace(day=1) - dt.timedelta(days=1)


def period_start(until: dt.date, months: int) -> dt.date:
    """The first day of the first of `months` months ending with `until`'s month."""
    index = until.year * 12 + until.month - 1 - (months - 1)
    return dt.date(index // 12, index % 12 + 1, 1)


class Command(BaseCommand):
    """Add demo business data through the services (manual use only)."""

    help = (
        "Add months of demo data (leads, invoices, payments, refunds, vendor dues, expenses, "
        "cases, attendance, payroll) to the demo company. Only adds; never changes existing rows."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        """Options."""
        parser.add_argument("--months", type=int, default=12, help="How many months (1–24).")
        parser.add_argument(
            "--until", help="Last day of the period, YYYY-MM-DD (default: end of last month)."
        )
        parser.add_argument(
            "--seed", type=int, default=42, help="Random seed (same seed, same data)."
        )
        parser.add_argument("--no-input", action="store_true", help="Do not ask for confirmation.")
        parser.add_argument(
            "--allow-non-debug",
            action="store_true",
            help="Run even though DEBUG is off (e.g. a staging server for a client demo).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        """Check, confirm, then add the data in one transaction."""
        start, end = self._period(options)
        if not settings.DEBUG and not options["allow_non_debug"]:
            raise CommandError(
                "DEBUG is off. If this really is a demo or staging database, pass --allow-non-debug."
            )
        try:
            runner.check_providers()
            context = runner.build_context(options["seed"], start, end)
        except runner.DemoSetupError as exc:
            raise CommandError(str(exc)) from exc
        if runner.already_loaded():
            self.stdout.write("Demo data is already loaded. Nothing was added.")
            return
        database = connection.settings_dict
        self.stdout.write(
            f"This adds demo data from {start:%d %b %Y} to {end:%d %b %Y} (seed {options['seed']}) "
            f"to the {database['ENGINE'].rsplit('.', 1)[-1]} database {database['NAME']}.\n"
            "Existing rows are not changed or deleted."
        )
        if not options["no_input"] and input("Type 'yes' to continue: ").strip().lower() != "yes":
            self.stdout.write("Cancelled. Nothing was added.")
            return
        before = runner.model_counts()
        last_alert = runner.last_notification_pk()
        with transaction.atomic():
            counts = runner.generate(context)
            runner.quiet_notifications(last_alert)
        self.stdout.write(self.style.SUCCESS("Demo data added:"))
        for name, value in sorted(counts.items()):
            self.stdout.write(f"  {name}: {value}")
        self.stdout.write("Rows added per table:")
        for label, added in runner.summary_rows(before, runner.model_counts()):
            self.stdout.write(f"  {label}: {added}")

    def _period(self, options: dict[str, Any]) -> tuple[dt.date, dt.date]:
        months = options["months"]
        if not 1 <= months <= 24:
            raise CommandError("--months must be between 1 and 24.")
        today = timezone.localdate()
        if options["until"]:
            until = parse_date(options["until"])
            if until is None:
                raise CommandError("--until must be a date like 2026-11-30.")
        else:
            until = default_until(today)
        if until > today:
            raise CommandError("--until cannot be in the future.")
        return period_start(until, months), until
