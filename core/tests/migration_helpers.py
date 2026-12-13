"""Helpers for data-migration tests.

`migrate()` moves the test database to a migration state and returns that state's models.
Rows are made with those historical models, which write no audit entries: SQLite's
append-only trigger would otherwise stop the database flush after a `transaction=True` test.
"""

from __future__ import annotations

from typing import Any

from django.db import connection
from django.db.migrations.executor import MigrationExecutor


def migrate(target: list[tuple[str, str]]) -> Any:
    """Migrate to `target` and return the historical app registry at that state.

    Every other app that `target` depends on goes back to its newest migration in that history
    too, so the tables match the returned models (a later migration of another app, such as the
    branch removal, would otherwise already have dropped a column those models still have).
    """
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    graph = executor.loader.graph
    history = {node for key in target for node in graph.forwards_plan(key)}
    named = {app for app, _name in target}
    full = list(target) + [
        max(node for node in history if node[0] == app)
        for app in sorted({app for app, _name in history} - named)
    ]
    executor.migrate(full)
    return executor.loader.project_state(full).apps


def latest(app: str) -> list[tuple[str, str]]:
    """The newest migrations, to put the database back afterwards.

    Every app's leaf, not only `app`'s: going back in one app also undoes later migrations of
    other apps that depend on it (company's branch removal depends on every app), and those must
    be redone too.
    """
    executor = MigrationExecutor(connection)
    return list(executor.loader.graph.leaf_nodes())


def make_base_rows(apps: Any) -> dict[str, Any]:
    """A Dhaka and a Chattogram branch, a staff user and a customer, without audit entries."""
    Branch = apps.get_model("company", "Branch")
    User = apps.get_model("users", "User")
    Customer = apps.get_model("customers", "Customer")
    dhk = Branch.objects.create(name="Dhaka", code="DHK")
    ctg = Branch.objects.create(name="Chattogram", code="CTG")
    user = User.objects.create(email="staff@musafir.test", full_name="Sample Staff")
    customer = Customer.objects.create(name="Sample Customer", branch=dhk, owner=user)
    return {"dhk": dhk, "ctg": ctg, "user": user, "customer": customer}


def reseed_reference_rows() -> None:
    """Put back the rows data migrations seed (countries, lead sources).

    A `transaction=True` test ends with a flush that empties every table, and `--reuse-db`
    keeps that empty database for the next run, so the session fixture calls this first.
    Both steps only add missing rows.
    """
    from importlib import import_module

    from django.apps import apps

    import_module("core.migrations.0007_seed_countries").seed(apps, None)
    LeadSource = apps.get_model("crm", "LeadSource")
    sources = import_module("crm.migrations.0003_fill_sources_and_tags").STANDARD_SOURCES
    for order, (code, name, kind) in enumerate(sources):
        if not LeadSource.objects.filter(code=code).exists():
            LeadSource.objects.bulk_create(
                [LeadSource(code=code, name=name, kind=kind, sort_order=order)]
            )
