#!/usr/bin/env sh
# Pre-merge gates (constitution: Development Workflow 4; quickstart "Quality gates").
# Usage: scripts/check_quality.sh   (inside the venv or the web container)
set -e
black --check .
flake8
mypy .
python manage.py makemigrations --check --dry-run
pytest -o addopts="" --create-db --cov --cov-report=term
# ≥ 80% overall is enforced by [tool.coverage.report] fail_under in pyproject.toml.
# 100% branch coverage on money, booking and payment code (Constitution IV):
coverage report --fail-under=100 --include="sales/services.py,sales/amounts.py,sales/querysets.py,vendors/services.py,finance/services.py,finance/reports.py"
