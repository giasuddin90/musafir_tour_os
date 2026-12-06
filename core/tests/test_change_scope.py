"""Tests for scripts/change_scope.py: which tests and pages each kind of change triggers."""

import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "change_scope.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("change_scope", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    # dataclasses look the module up in sys.modules while the class is created.
    sys.modules["change_scope"] = module
    spec.loader.exec_module(module)
    return module


cs = _load_script()

FRONTEND = "core/tests/test_frontend_rules.py"

# A tiny project with the same shape as the real one.
PROJECT_FILES = {
    "core/__init__.py": "",
    "core/money.py": "",
    "core/tests/__init__.py": "",
    "core/tests/test_frontend_rules.py": "",
    "core/tests/test_core_views.py": "",
    "core/tests/test_menu.py": "",
    "users/__init__.py": "",
    "users/views.py": "",
    "users/tests/__init__.py": "",
    "sales/__init__.py": "",
    "sales/views.py": "",
    "sales/amounts.py": "",
    "sales/models.py": "",
    "sales/services.py": "from customers.services import find_customer\n",
    "sales/tests/__init__.py": "",
    "sales/tests/factories.py": "",
    "sales/tests/test_vat.py": "",
    "sales/tests/test_views.py": "",
    "customers/__init__.py": "",
    "customers/models.py": "",
    "customers/services.py": "",
    "customers/tests/__init__.py": "",
    "customers/tests/test_models.py": "",
    "crm/__init__.py": "",
    "crm/views.py": "from customers import services as customer_services\n",
    "crm/tests/__init__.py": "",
    "crm/tests/test_leads.py": "from sales.tests.factories import InvoiceFactory\n",
    "finance/__init__.py": "",
    "finance/reports.py": "import customers.models\n",
    "finance/tests/__init__.py": "",
    "templates/base.html": "",
    "templates/includes/card.html": "",
    "templates/crm/lead_board.html": "",
    "templates/sales/_line.html": "",
    "templates/sales/invoice_detail.html": (
        '{% include "sales/_line.html" %}\n'
        "<link href=\"{% static 'css/pages/invoice.css' %}\">\n"
    ),
    "templates/sales/invoice_form.html": '<form data-module="line-actions invoice"></form>\n',
    "templates/sales/print/invoice.html": "<link href=\"{% static 'css/pages/print.css' %}\">\n",
    "static/css/tokens.css": "",
    "static/css/pages/invoice.css": "",
    "static/css/pages/print.css": "",
    "static/js/modules/invoice.js": "",
    "README.md": "",
}


@pytest.fixture
def project(tmp_path):
    for name, text in PROJECT_FILES.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return tmp_path


def plan_for(project, *files):
    return cs.build_plan(list(files), project)


# --- Test scope ---------------------------------------------------------------------------------


def test_docs_only_needs_nothing(project):
    plan = plan_for(project, "README.md", "docs/operations.md", "prd and design/x.pdf")
    assert not plan.needs_tests
    assert not plan.needs_responsive


def test_single_test_file_runs_only_that_file(project):
    plan = plan_for(project, "sales/tests/test_vat.py")
    assert plan.tests == {"sales/tests/test_vat.py"}
    assert plan.lint_files == {"sales/tests/test_vat.py"}


def test_deleted_test_file_runs_its_app(project):
    plan = plan_for(project, "sales/tests/test_gone.py")
    assert plan.tests == {"sales/tests"}


def test_app_code_runs_the_app_tests(project):
    plan = plan_for(project, "sales/views.py")
    assert plan.tests == {"sales/tests"}
    assert not plan.full_suite
    assert not plan.check_migrations
    assert plan.lint_files == {"sales/views.py"}


def test_services_change_also_runs_importing_apps(project):
    plan = plan_for(project, "customers/services.py")
    assert plan.tests == {"customers/tests", "sales/tests", "crm/tests"}


def test_models_change_runs_importers_and_migration_check(project):
    plan = plan_for(project, "customers/models.py")
    assert plan.tests == {"customers/tests", "finance/tests"}
    assert plan.check_migrations


def test_shared_test_factories_run_importing_apps(project):
    plan = plan_for(project, "sales/tests/factories.py")
    assert plan.tests == {"sales/tests", "crm/tests"}


def test_money_file_adds_full_branch_coverage(project):
    plan = plan_for(project, "sales/amounts.py")
    assert plan.money_files == {"sales/amounts.py"}
    commands = "\n".join(cs.commands(plan))
    assert "--cov=sales" in commands
    assert "--cov-fail-under=0" in commands
    assert "coverage report --fail-under=100 --include=sales/amounts.py" in commands


def test_migration_checks_migrations_with_a_fresh_database(project):
    plan = plan_for(project, "sales/migrations/0002_add_field.py")
    assert plan.tests == {"sales/tests"}
    assert plan.check_migrations
    assert not plan.lint_files
    commands = "\n".join(cs.commands(plan))
    assert "makemigrations --check --dry-run" in commands
    assert "--create-db" in commands


@pytest.mark.parametrize(
    "changed", ["core/money.py", "users/views.py", "pyproject.toml", "requirements.txt"]
)
def test_shared_foundations_run_the_full_suite(project, changed):
    plan = plan_for(project, changed)
    assert plan.full_suite
    pytest_command = [c for c in cs.commands(plan) if "pytest" in c][0]
    assert pytest_command == ".venv/bin/pytest"


def test_this_script_runs_its_own_tests(project):
    plan = plan_for(project, "scripts/change_scope.py")
    assert plan.tests == {"core/tests/test_change_scope.py"}


def test_unknown_files_are_ignored(project):
    plan = plan_for(project, "scripts/backup.sh", ".claude/agents/test-runner.md")
    assert not plan.needs_tests


# --- Front end -----------------------------------------------------------------------------------


def test_app_template_runs_view_tests_and_checks_that_page(project):
    plan = plan_for(project, "templates/sales/invoice_form.html")
    assert plan.tests == {FRONTEND, "sales/tests/test_views.py"}
    assert plan.templates == {"sales/invoice_form.html"}


def test_template_of_app_without_view_tests_runs_the_app(project):
    plan = plan_for(project, "templates/crm/lead_board.html")
    assert plan.tests == {FRONTEND, "crm/tests"}


def test_partial_is_checked_through_the_pages_that_include_it(project):
    plan = plan_for(project, "templates/sales/_line.html")
    assert plan.templates == {"sales/invoice_detail.html"}


@pytest.mark.parametrize(
    "changed", ["templates/base.html", "templates/includes/card.html", "static/css/tokens.css"]
)
def test_shared_layout_checks_representative_pages(project, changed):
    plan = plan_for(project, changed)
    assert set(cs.SHELL_TESTS) <= plan.tests
    assert plan.templates == set(cs.REPRESENTATIVE_TEMPLATES)


def test_page_css_checks_pages_that_link_it(project):
    plan = plan_for(project, "static/css/pages/invoice.css")
    assert plan.templates == {"sales/invoice_detail.html"}
    assert plan.tests == set(cs.SHELL_TESTS)


def test_js_module_checks_pages_that_load_it(project):
    plan = plan_for(project, "static/js/modules/invoice.js")
    assert plan.templates == {"sales/invoice_form.html"}


def test_unused_page_asset_falls_back_to_representative_pages(project):
    plan = plan_for(project, "static/js/modules/unused.js")
    assert plan.templates == set(cs.REPRESENTATIVE_TEMPLATES)


def test_print_changes_ask_for_print_preview(project):
    assert plan_for(project, "static/css/pages/print.css").print_check
    assert plan_for(project, "templates/sales/print/invoice.html").print_check
    assert not plan_for(project, "templates/sales/invoice_form.html").print_check


def test_plan_serialises_to_json(project):
    data = plan_for(project, "sales/views.py", "templates/sales/invoice_form.html").to_dict()
    assert json.loads(json.dumps(data))["tests"] == [FRONTEND, "sales/tests"]
    assert data["responsive"]["widths"] == [360, 768, 1280]


# --- Git, fingerprints and the Stop hook ---------------------------------------------------------


def git(project, *args):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *args],
        cwd=project,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(project):
    git(project, "init", "-q")
    git(project, "add", ".")
    git(project, "commit", "-q", "-m", "start")
    return project


def test_changed_files_lists_modified_and_untracked(repo):
    (repo / "sales/views.py").write_text("x = 1\n")
    (repo / "sales/forms.py").write_text("")
    (repo / ".claude/state").mkdir(parents=True)
    (repo / ".claude/state/tests.sha").write_text("abc")
    assert cs.changed_files(repo) == [".claude/state/tests.sha", "sales/forms.py", "sales/views.py"]


def test_changed_files_outside_git_is_empty(tmp_path):
    assert cs.changed_files(tmp_path) == []


def test_hook_allows_stop_when_nothing_changed(repo):
    assert cs.run_hook("{}", repo) is None


def test_hook_blocks_until_tests_are_marked_verified(repo):
    (repo / "sales/views.py").write_text("x = 1\n")
    reply = json.loads(cs.run_hook("{}", repo))
    assert reply["decision"] == "block"
    assert "test-runner" in reply["reason"]
    assert "sales/tests" in reply["reason"]
    assert "responsive-checker" not in reply["reason"]

    cs.mark_verified(cs.build_plan(cs.changed_files(repo), repo), "tests", repo)
    assert cs.run_hook("{}", repo) is None

    (repo / "sales/views.py").write_text("x = 2\n")
    assert cs.run_hook("{}", repo) is not None


def test_hook_asks_for_responsive_check_separately(repo):
    (repo / "templates/sales/print/invoice.html").write_text("<p>changed</p>\n")
    plan = cs.build_plan(cs.changed_files(repo), repo)
    cs.mark_verified(plan, "tests", repo)
    reason = json.loads(cs.run_hook("{}", repo))["reason"]
    assert "responsive-checker" in reason
    assert "sales/print/invoice.html" in reason
    assert "print preview" in reason
    assert "test-runner" not in reason

    cs.mark_verified(plan, "responsive", repo)
    assert cs.run_hook("{}", repo) is None


def test_python_change_after_responsive_pass_does_not_recheck_pages(repo):
    (repo / "templates/sales/invoice_form.html").write_text("<p>changed</p>\n")
    cs.mark_verified(cs.build_plan(cs.changed_files(repo), repo), "responsive", repo)
    (repo / "sales/views.py").write_text("x = 1\n")
    reason = json.loads(cs.run_hook("{}", repo))["reason"]
    assert "test-runner" in reason
    assert "responsive-checker" not in reason


def test_hook_never_blocks_twice_in_a_row(repo):
    (repo / "sales/views.py").write_text("x = 1\n")
    assert cs.run_hook('{"stop_hook_active": true}', repo) is None


def test_hook_treats_bad_input_as_empty(repo):
    (repo / "sales/views.py").write_text("x = 1\n")
    assert cs.run_hook("not json", repo) is not None


def test_hook_never_fails_the_turn(repo, monkeypatch):
    def boom(*args):
        raise RuntimeError("broken")

    monkeypatch.setattr(cs, "build_plan", boom)
    (repo / "sales/views.py").write_text("x = 1\n")
    assert cs.run_hook("{}", repo) is None


# --- Command line --------------------------------------------------------------------------------


def test_cli_prints_plan_and_marks_verified(repo, monkeypatch, capsys):
    monkeypatch.setattr(cs, "ROOT", repo)
    (repo / "sales/views.py").write_text("x = 1\n")

    assert cs.main([]) == 0
    assert json.loads(capsys.readouterr().out)["tests"] == ["sales/tests"]

    monkeypatch.setattr(sys, "stdin", io.StringIO("{}"))
    assert cs.main(["--hook"]) == 0
    assert json.loads(capsys.readouterr().out)["decision"] == "block"

    assert cs.main(["--mark-verified", "tests"]) == 0
    capsys.readouterr()
    monkeypatch.setattr(sys, "stdin", io.StringIO("{}"))
    assert cs.main(["--hook"]) == 0
    assert capsys.readouterr().out == ""


# --- The real project ----------------------------------------------------------------------------


def test_named_files_exist_in_the_project():
    for template in cs.REPRESENTATIVE_TEMPLATES:
        assert (REPO / "templates" / template).is_file(), template
    for test_file in cs.SHELL_TESTS:
        assert (REPO / test_file).is_file(), test_file
    for money_file in cs.MONEY_FILES:
        assert (REPO / money_file).is_file(), money_file
