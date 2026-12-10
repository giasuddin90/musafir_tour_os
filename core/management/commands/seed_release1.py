"""`python manage.py seed_release1 [--demo]` — roles, templates and reference data (quickstart.md)."""

from __future__ import annotations

import secrets
from importlib import import_module
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from core.seed import seed_roles, seed_templates

APP_SEEDS = [
    "company",
    "vendors",
    "crm",
    "messaging",
    "sales",
    "finance",
    "customers",
    "hr",
    "operations",
    "investments",
    "knowledge",
]


class Command(BaseCommand):
    """Load Release-1 seed data; `--demo` adds the quickstart demo company."""

    help = "Seed roles, permissions, templates and reference data; --demo adds demo data."

    def add_arguments(self, parser: Any) -> None:
        """Options."""
        parser.add_argument(
            "--demo", action="store_true", help="Also create demo branches, users and records."
        )
        parser.add_argument(
            "--passwords-file",
            default="",
            help="Where to write the demo sign-ins (default: .env.demo in the project folder).",
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        """Run every app's seed in order."""
        roles = seed_roles()
        self.stdout.write(f"Roles: {', '.join(roles)}")
        self.stdout.write(f"Message templates created: {seed_templates()}")
        context: dict[str, Any] = {"roles": roles, "passwords": {}, "demo": options["demo"]}
        for app in APP_SEEDS:
            try:
                module = import_module(f"{app}.seed")
            except ModuleNotFoundError:
                continue
            module.seed(context, self.stdout)
        if options["demo"] and context["passwords"]:
            path = Path(options["passwords_file"] or Path(settings.BASE_DIR) / ".env.demo")
            lines = [f"{email}={password}" for email, password in context["passwords"].items()]
            path.write_text("# Demo sign-ins (not committed)\n" + "\n".join(lines) + "\n")
            self.stdout.write(f"Demo passwords written to {path.name}")
        self.stdout.write(self.style.SUCCESS("Seed complete."))


def new_password() -> str:
    """A random demo password."""
    return secrets.token_urlsafe(9)
