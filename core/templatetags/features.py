"""`feature_on`: hide links to pages switched off in `features.json`."""

from django import template

from core import features

register = template.Library()


@register.filter
def feature_on(value: str) -> bool:
    """`"crm:report"|feature_on` (a sidebar item) or `some_url|feature_on` (any path) is live."""
    value = str(value)
    return features.path_enabled(value) if value.startswith("/") else features.is_on(value)
