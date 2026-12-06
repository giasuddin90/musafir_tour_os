#!/usr/bin/env python
"""Pick the smallest safe test and responsive-check scope for the uncommitted changes.

Used three ways:

- by hand: ``.venv/bin/python scripts/change_scope.py`` prints the plan as JSON;
- by the Claude Code Stop hook (``--hook``): when changed code has not been checked yet, it asks
  Claude to run the ``test-runner`` and/or ``responsive-checker`` sub-agents before finishing;
- by those agents (``--mark-verified tests|responsive``) after a clean run, so the hook goes quiet
  until the files change again.

Standard library only, so the hook still works when Django itself is broken.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import shlex
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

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
# Pages that show the shared layout well; checked when shared CSS/JS or templates change.
REPRESENTATIVE_TEMPLATES = (
    "core/home.html",
    "sales/invoice_list.html",
    "sales/invoice_detail.html",
    "customers/customer_list.html",
    "messaging/inbox.html",
    "crm/lead_board.html",
)
SHARED_TEMPLATE_PREFIXES = ("base.html", "includes/")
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
    """Pages to open in the browser for a changed template (a partial maps to its includers)."""
    if not _is_partial(template):
        return {template}
    return templates_containing(template, root) or {template}


# --- Building the plan ---------------------------------------------------------------------------


def _ignored(path: str) -> bool:
    return path.startswith(IGNORED_PREFIXES) or path.endswith(IGNORED_SUFFIXES)


def _add_python(plan: Plan, path: str, apps: set[str], root: Path) -> None:
    parts = path.split("/")
    app = parts[0]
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
        plan.templates.update(REPRESENTATIVE_TEMPLATES)
    else:
        app = template.split("/")[0]
        if app in apps:
            plan.tests.update(view_tests(app, root))
        plan.templates.update(pages_for(template, root))
    if "/print/" in template or "print" in Path(template).name:
        plan.print_check = True


def _add_static(plan: Plan, path: str, root: Path) -> None:
    asset = path.removeprefix("static/")
    plan.test_inputs.add(path)
    plan.frontend_inputs.add(path)
    plan.tests.update(SHELL_TESTS)
    pages: set[str] = set()
    if asset.startswith("css/pages/"):
        pages = templates_containing(asset, root)
        plan.print_check = plan.print_check or asset == "css/pages/print.css"
    elif asset.startswith("js/modules/"):
        pages = templates_loading_module(Path(asset).stem, root)
    pages = {page for template in pages for page in pages_for(template, root)}
    plan.templates.update(pages or REPRESENTATIVE_TEMPLATES)


def build_plan(files: Iterable[str], root: Path = ROOT) -> Plan:
    """Work out which tests and pages the changed ``files`` (repo-relative paths) need."""
    plan = Plan(root=root)
    apps = discover_apps(root)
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
            _add_static(plan, path, root)
        elif top in apps and path.endswith(".py"):
            _add_python(plan, path, apps, root)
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


# --- Git, fingerprints and the hook --------------------------------------------------------------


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


def hook_reason(plan: Plan, tests: bool, responsive: bool) -> str:
    """The message the Stop hook shows Claude: which sub-agents to run, with what."""
    lines = ["Changed code has not been checked yet (scripts/change_scope.py). Before you finish:"]
    if tests:
        lines.append(f"- Use the test-runner agent. Scope: {plan.summary()}. Commands:")
        lines += [f"    {c}" for c in commands(plan)]
    if responsive:
        pages = ", ".join(sorted(plan.templates))
        widths = ", ".join(str(w) for w in WIDTHS)
        lines.append(
            "- Start the musafir-dev preview if it is not running, then use the responsive-checker"
            f" agent for these templates at {widths}px: {pages}."
        )
        if plan.print_check:
            lines.append("  Also check the print preview of the print pages.")
    if tests and responsive:
        lines.append("Run both agents at the same time.")
    lines.append(
        "Fix what they report (then run the agent again), or tell the user what is still failing."
    )
    return "\n".join(lines)


def run_hook(stdin_text: str, root: Path = ROOT) -> str | None:
    """Stop-hook reply: a JSON "block" decision, or None to let Claude stop."""
    try:
        data = json.loads(stdin_text or "{}")
    except ValueError:
        data = {}
    if isinstance(data, dict) and data.get("stop_hook_active"):
        return None  # Claude is already acting on our last reply; never trap it in a loop.
    try:
        plan = build_plan(changed_files(root), root)
        tests, responsive = is_pending(plan, "tests", root), is_pending(plan, "responsive", root)
    except Exception:  # noqa: BLE001 - a broken helper must never stop Claude from finishing.
        logger.exception("change_scope hook failed")
        return None
    if not (tests or responsive):
        return None
    return json.dumps({"decision": "block", "reason": hook_reason(plan, tests, responsive)})


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--hook", action="store_true", help="act as the Claude Code Stop hook")
    group.add_argument("--mark-verified", choices=CHECKS, help="record that a check passed")
    args = parser.parse_args(argv)

    if args.hook:
        reply = run_hook(sys.stdin.read(), ROOT)
        if reply:
            sys.stdout.write(reply + "\n")
        return 0
    plan = build_plan(changed_files(ROOT), ROOT)
    if args.mark_verified:
        mark_verified(plan, args.mark_verified, ROOT)
        sys.stdout.write(f"Marked {args.mark_verified} verified for the current changes.\n")
        return 0
    sys.stdout.write(json.dumps(plan.to_dict(), indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
