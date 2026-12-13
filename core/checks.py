"""System checks for core: the release switches file (`features.json`) matches the sidebar."""

from typing import Any

from django.core.checks import Error, register
from django.core.exceptions import ImproperlyConfigured

from core import features


@register()
def check_features(app_configs: Any, **kwargs: Any) -> list[Error]:
    """Every sidebar group and item is listed once, as true or false, and nothing else is."""
    path = features.file_path()
    if path is None:
        return []
    hint = "Edit features.json (see CLAUDE.md, Release switches)."
    try:
        data = features.read_file(path)
    except ImproperlyConfigured as exc:
        return [Error(str(exc), hint=hint, id="core.E101")]
    return [
        Error(f"{path.name}: {problem}", hint=hint, id="core.E101")
        for problem in features.problems(data)
    ]
