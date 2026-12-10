"""`seed_release1 --demo --passwords-file`: demo sign-ins go where the caller asks."""

from io import StringIO

import pytest
from django.core.management import call_command

pytestmark = pytest.mark.django_db


def test_demo_passwords_go_to_the_given_file(settings, tmp_path):
    settings.BASE_DIR = tmp_path
    target = tmp_path / "preview" / "passwords.env"
    target.parent.mkdir()

    call_command("seed_release1", "--demo", passwords_file=str(target), stdout=StringIO())

    assert "owner@musafir.test=" in target.read_text()
    assert not (tmp_path / ".env.demo").exists()  # the developer's own file is left alone
