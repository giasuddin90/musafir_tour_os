#!/usr/bin/env python
"""Pick the smallest safe test and responsive-check scope for the uncommitted changes.

Used these ways:

- by hand: ``.venv/bin/python scripts/change_scope.py`` prints the plan as JSON;
- by the full-site responsive check: ``--all-pages [--app sales …]`` lists every page template;
- by the ``test-runner`` and ``responsive-checker`` agents, for their scope, and after a clean run
  (``--mark-verified tests|responsive``), so the plan's ``pending`` shows that check as done until
  the files change again.

Standard library only, so it still works when Django itself is broken.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = Path(".claude") / "state"
CHECKS = ("tests", "responsive")

# Shared building blocks (base models, permissions, audit): a change can break any app.
FULL_SUITE_APPS = frozenset({"core", "users", "audit"})
FULL_SUITE_FILES = frozenset(
    {"conftest.py", "pyproject.toml", "requirements.txt", "setup.cfg", "manage.py"}
)
# Modules other apps import, so the apps that import them are tested too.
SHARED_MODULES = frozenset({"services", "models", "querysets", "constants", "amounts", "factories"})
# Money code that must keep 100% branch coverage (CLAUDE.md, "Tests").
MONEY_FILES = frozenset(
    {
        "sales/services.py",
        "sales/amounts.py",
        "sales/querysets.py",
        "vendors/services.py",
        "finance/services.py",
        "finance/reports.py",
    }
)
# Tooling scripts that have their own tests.
SCRIPT_TESTS = {"scripts/change_scope.py": "core/tests/test_change_scope.py"}
IGNORED_PREFIXES = ("docs/", "prd and design/", ".claude/", "media/")
IGNORED_SUFFIXES = (".md",)

FRONTEND_TESTS = ("core/tests/test_frontend_rules.py",)
# Tests for the shared page shell (base template, menu, CSS/JS rules).
SHELL_TESTS = (
    "core/tests/test_frontend_rules.py",
    "core/tests/test_core_views.py",
    "core/tests/test_menu.py",
)
SHARED_TEMPLATE_PREFIXES = ("base.html", "includes/")
# Templates at the top of templates/ that are not pages you can open (shell, error pages).
NOT_PAGES = frozenset({"base.html", "403.html", "404.html", "500.html"})
WIDTHS = (360, 768, 1280)

PY = ".venv/bin/"
DATA_MODULE_RE = re.compile(r'data-module="([^"]*)"')


@dataclass
class Plan:
    """What to check for a set of changed files."""

    root: Path = ROOT
    full_suite: bool = False
    tests: set[str] = field(default_factory=set)
    money_files: set[str] = field(default_factory=set)
    check_migrations: bool = False
    lint_files: set[str] = field(default_factory=set)
    templates: set[str] = field(default_factory=set)
    print_check: bool = False
    # Modules (apps) being worked on: apps with a changed file, or the module a changed page
    # CSS/JS file belongs to. Pages outside them are never opened by the module check.
    modules: set[str] = field(default_factory=set)
    # Changed front-end files whose pages (or some of them) are not opened, and why.
    not_checked: dict[str, str] = field(default_factory=dict)
    # Changed files behind each check; their contents make the "verified" fingerprint.
    test_inputs: set[str] = field(default_factory=set)
    frontend_inputs: set[str] = field(default_factory=set)

    @property
    def needs_tests(self) -> bool:
        """True when some changed file can affect the test suite."""
        return bool(self.test_inputs)

    @property
    def needs_responsive(self) -> bool:
        """True when some page should be checked in the browser."""
        return bool(self.templates)

    def pytest_targets(self) -> list[str]:
        """Test paths to pass to pytest, without paths already covered by a folder."""
        if self.full_suite:
            return []
        return sorted(
            t for t in self.tests if not any(t.startswith(d + "/") for d in self.tests if d != t)
        )

    def summary(self) -> str:
        """One line naming the test scope."""
        scope = "full suite" if self.full_suite else ", ".join(self.pytest_targets()) or "lint only"
        extras = []
        if self.money_files:
            extras.append("100% branch coverage on " + ", ".join(sorted(self.money_files)))
        if self.check_migrations:
            extras.append("migration check")
        return scope + (f" (+ {'; '.join(extras)})" if extras else "")

    def to_dict(self) -> dict[str, Any]:
        """The plan as JSON-ready data, including the commands to run."""
        return {
            "full_suite": self.full_suite,
            "tests": self.pytest_targets(),
            "money_files": sorted(self.money_files),
            "check_migrations": self.check_migrations,
            "lint_files": sorted(self.lint_files),
            "commands": commands(self),
            "responsive": {
                "templates": sorted(self.templates),
                "widths": list(WIDTHS),
                "print_check": self.print_check,
                "modules": sorted(self.modules),
                "not_checked": dict(sorted(self.not_checked.items())),
            },
        }


# --- Reading the project -------------------------------------------------------------------------


def discover_apps(root: Path) -> set[str]:
    """Top-level Python packages that have a tests folder (the Django apps)."""
    return {
        p.name
        for p in root.iterdir()
        if p.is_dir() and (p / "__init__.py").is_file() and (p / "tests").is_dir()
    }


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def importing_apps(module: str, apps: Iterable[str], root: Path) -> set[str]:
    """Apps with a Python file that imports ``module`` (dotted path, e.g. ``customers.services``)."""
    package, _, name = module.rpartition(".")
    dotted, pkg, leaf = re.escape(module), re.escape(package), re.escape(name)
    pattern = re.compile(
        rf"^\s*(?:from\s+{dotted}\s+import\b|import\s+{dotted}\b"
        rf"|from\s+{pkg}\s+import\s+[^\n]*\b{leaf}\b)",
        re.MULTILINE,
    )
    found = set()
    for app in apps:
        for path in (root / app).rglob("*.py"):
            if "migrations" not in path.parts and pattern.search(_read(path)):
                found.add(app)
                break
    return found


def view_tests(app: str, root: Path) -> set[str]:
    """An app's view tests, or the whole app's tests when it has none."""
    files = sorted((root / app / "tests").glob("test*views*.py"))
    return {f"{app}/tests/{f.name}" for f in files} or {f"{app}/tests"}


def _templates(root: Path) -> Iterable[tuple[str, str]]:
    base = root / "templates"
    for path in sorted(base.rglob("*.html")):
        yield path.relative_to(base).as_posix(), _read(path)


def templates_containing(text: str, root: Path) -> set[str]:
    """Templates whose source contains ``text`` (an asset path or an included template)."""
    return {name for name, source in _templates(root) if text in source}


def templates_loading_module(module: str, root: Path) -> set[str]:
    """Templates that ask main.js for a JS module with ``data-module="… module …"``."""
    return {
        name
        for name, source in _templates(root)
        if any(module in m.split() for m in DATA_MODULE_RE.findall(source))
    }


def _is_partial(template: str) -> bool:
    name = Path(template).name
    return name.startswith("_") or "/includes/" in template or "/modals/" in template


def pages_for(template: str, root: Path) -> set[str]:
    """Pages to open for a changed app template: itself, or for a partial its own app's includers."""
    if not _is_partial(template):
        return {template}
    app = template.split("/")[0] + "/"
    return {t for t in templates_containing(template, root) if t.startswith(app)} or {template}


def all_pages(root: Path = ROOT, apps: Iterable[str] = ()) -> list[str]:
    """Every page template (no partials, shell or error pages), optionally only of ``apps``."""
    prefixes = tuple(f"{app}/" for app in apps)
    return sorted(
        name
        for name, _ in _templates(root)
        if name not in NOT_PAGES
        and not name.startswith(SHARED_TEMPLATE_PREFIXES)
        and not _is_partial(name)
        and (not prefixes or name.startswith(prefixes))
    )


# --- Building the plan ---------------------------------------------------------------------------


def _ignored(path: str) -> bool:
    return path.startswith(IGNORED_PREFIXES) or path.endswith(IGNORED_SUFFIXES)


def _add_python(plan: Plan, path: str, apps: set[str], root: Path) -> None:
    parts = path.split("/")
    app = parts[0]
    plan.modules.add(app)
    plan.test_inputs.add(path)
    if "migrations" in parts:
        plan.check_migrations = True
    else:
        plan.lint_files.add(path)
    is_test_file = len(parts) > 2 and parts[1] == "tests" and parts[-1].startswith("test_")
    if is_test_file and (root / path).is_file():
        plan.tests.add(path)
        return
    if parts[-1] == "models.py":
        plan.check_migrations = True
    if app in FULL_SUITE_APPS:
        plan.full_suite = True
        return
    if path in MONEY_FILES:
        plan.money_files.add(path)
    plan.tests.add(f"{app}/tests")
    if Path(path).stem in SHARED_MODULES:
        module = ".".join(Path(path).with_suffix("").parts)
        plan.tests.update(f"{a}/tests" for a in importing_apps(module, apps, root))


def _add_template(plan: Plan, path: str, apps: set[str], root: Path) -> None:
    template = path.removeprefix("templates/")
    plan.test_inputs.add(path)
    plan.frontend_inputs.add(path)
    plan.tests.update(FRONTEND_TESTS)
    if template.startswith(SHARED_TEMPLATE_PREFIXES):
        plan.tests.update(SHELL_TESTS)
        plan.not_checked[path] = SHARED_REASON
        return
    app = template.split("/")[0]
    if app in apps:
        plan.modules.add(app)
        plan.tests.update(view_tests(app, root))
    plan.templates.update(pages_for(template, root))


SHARED_REASON = "shared by every module: run responsive-checker-full by hand"


def _add_static(plan: Plan, path: str, root: Path) -> dict[str, set[str]]:
    """Record a changed asset; for a page CSS/JS file return its pages grouped by module."""
    plan.test_inputs.add(path)
    plan.frontend_inputs.add(path)
    plan.tests.update(SHELL_TESTS)
    asset = path.removeprefix("static/")
    loaders: set[str] = set()
    if asset.startswith("css/pages/"):
        loaders = templates_containing(asset, root)
    elif asset.startswith("js/modules/"):
        loaders = templates_loading_module(Path(asset).stem, root)
    by_module: dict[str, set[str]] = {}
    for loader in loaders:
        if loader.startswith(SHARED_TEMPLATE_PREFIXES):
            continue  # loaded by the shell: every page has it
        for page in pages_for(loader, root):
            if "/" in page:  # error pages at the top of templates/ belong to no module
                by_module.setdefault(page.split("/")[0], set()).add(page)
    return by_module


def _add_page_asset(
    plan: Plan, path: str, by_module: dict[str, set[str]], worked: set[str]
) -> None:
    """Open an asset's pages in the modules being worked on, else in the module it belongs to.

    It belongs to the module with the most pages that load it. Pages of other modules that load
    it are left alone and listed, so the check never leaves the modules being worked on.
    """
    if not by_module:
        plan.not_checked[path] = SHARED_REASON
        return
    targets = worked & by_module.keys()
    if not targets:
        most = max(len(pages) for pages in by_module.values())
        targets = {m for m, pages in by_module.items() if len(pages) == most}
    plan.modules |= targets
    for module in targets:
        plan.templates |= by_module[module]
    others = sorted(by_module.keys() - targets)
    if others:
        used = ", ".join(
            f"{m} ({len(by_module[m])} page{'s' if len(by_module[m]) > 1 else ''})" for m in others
        )
        plan.not_checked[path] = f"also used by {used}: outside the modules being worked on"


def build_plan(files: Iterable[str], root: Path = ROOT) -> Plan:
    """Work out which tests and pages the changed ``files`` (repo-relative paths) need."""
    plan = Plan(root=root)
    apps = discover_apps(root)
    assets: dict[str, dict[str, set[str]]] = {}
    for path in sorted(set(files)):
        top = path.split("/")[0]
        if _ignored(path):
            continue
        if path in SCRIPT_TESTS:
            plan.test_inputs.add(path)
            plan.lint_files.add(path)
            plan.tests.add(SCRIPT_TESTS[path])
        elif path in FULL_SUITE_FILES:
            plan.test_inputs.add(path)
            plan.full_suite = True
        elif top == "templates" and path.endswith(".html"):
            _add_template(plan, path, apps, root)
        elif top == "static":
            assets[path] = _add_static(plan, path, root)
        elif top in apps and path.endswith(".py"):
            _add_python(plan, path, apps, root)
    worked = set(plan.modules)  # only apps with a changed file pick an asset's pages
    for path, by_module in assets.items():
        _add_page_asset(plan, path, by_module, worked)
    plan.print_check = any("/print/" in t or "print" in Path(t).name for t in plan.templates)
    return plan


def commands(plan: Plan) -> list[str]:
    """Shell commands (run from the project root) that check the plan's test scope."""
    result = []
    lint = " ".join(shlex.quote(f) for f in sorted(plan.lint_files) if (plan.root / f).is_file())
    if lint:
        result += [f"{PY}black --check {lint}", f"{PY}flake8 {lint}", f"{PY}mypy {lint}"]
    if plan.check_migrations:
        result.append(f"{PY}python manage.py makemigrations --check --dry-run")
    if not plan.needs_tests:
        return result
    args = [f"{PY}pytest", *plan.pytest_targets()]
    if plan.check_migrations:
        args.append("--create-db")  # the reused test database would miss the new schema
    if plan.money_files:
        args += [f"--cov={app}" for app in sorted({m.split("/")[0] for m in plan.money_files})]
        # Only part of the suite runs, so the project-wide 80% floor doesn't apply here.
        args += ["--cov-branch", "--cov-report=", "--cov-fail-under=0"]
    result.append(" ".join(args))
    if plan.money_files:
        include = ",".join(sorted(plan.money_files))
        result.append(f"{PY}coverage report --fail-under=100 --include={include}")
    return result


# --- Git and fingerprints ---------------------------------------------------------------------


def _git_paths(root: Path, *args: str) -> list[str]:
    out = subprocess.run(
        ["git", *args, "-z"], cwd=root, capture_output=True, text=True, check=True
    ).stdout
    return [p for p in out.split("\0") if p]


def changed_files(root: Path = ROOT) -> list[str]:
    """Uncommitted files (modified, deleted or untracked), or [] outside a git checkout."""
    try:
        files = _git_paths(root, "diff", "--name-only", "HEAD")
        files += _git_paths(root, "ls-files", "--others", "--exclude-standard")
    except (OSError, subprocess.CalledProcessError):
        return []
    return sorted(set(files))


def fingerprint(paths: Iterable[str], root: Path) -> str:
    """Hash of the given files' names and contents (deleted files count as deleted)."""
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(path.encode() + b"\0")
        file = root / path
        digest.update(file.read_bytes() if file.is_file() else b"<deleted>")
        digest.update(b"\0")
    return digest.hexdigest()


def _state_file(check: str, root: Path) -> Path:
    return root / STATE_DIR / f"{check}.sha"


def _inputs(plan: Plan, check: str) -> set[str]:
    return plan.test_inputs if check == "tests" else plan.frontend_inputs


def mark_verified(plan: Plan, check: str, root: Path = ROOT) -> None:
    """Record that ``check`` ("tests" or "responsive") passed for the files as they are now."""
    state = _state_file(check, root)
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(fingerprint(_inputs(plan, check), root))


def is_pending(plan: Plan, check: str, root: Path) -> bool:
    """True when ``check`` is needed and has not passed for the current file contents."""
    needed = plan.needs_tests if check == "tests" else plan.needs_responsive
    if not needed:
        return False
    state = _state_file(check, root)
    stored = state.read_text().strip() if state.is_file() else ""
    return stored != fingerprint(_inputs(plan, check), root)


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--mark-verified", choices=CHECKS, help="record that a check passed")
    group.add_argument("--all-pages", action="store_true", help="list every page template")
    parser.add_argument(
        "--app", action="append", default=[], help="with --all-pages: only this app"
    )
    args = parser.parse_args(argv)

    if args.all_pages:
        data = {"templates": all_pages(ROOT, args.app), "widths": list(WIDTHS)}
        sys.stdout.write(json.dumps(data, indent=2) + "\n")
        return 0

    plan = build_plan(changed_files(ROOT), ROOT)
    if args.mark_verified:
        mark_verified(plan, args.mark_verified, ROOT)
        sys.stdout.write(f"Marked {args.mark_verified} verified for the current changes.\n")
        return 0
    data = plan.to_dict()
    data["pending"] = {check: is_pending(plan, check, ROOT) for check in CHECKS}
    sys.stdout.write(json.dumps(data, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
