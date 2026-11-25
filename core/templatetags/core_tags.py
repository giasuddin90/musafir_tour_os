"""Small template helpers shared by every app."""

from typing import Any

from django import template
from django.utils.html import format_html

register = template.Library()


@register.filter
def humanize_choice(value: Any) -> str:
    """`PARTIALLY_PAID` → `Partially paid`."""
    text = str(value or "").replace("_", " ").strip()
    return text[:1].upper() + text[1:].lower() if text else ""


@register.filter
def masked(value: Any, show: bool = False) -> str:
    """Show an identity number only when allowed; otherwise mask all but the last two characters."""
    text = str(value or "")
    if show or not text:
        return text
    return "•" * max(len(text) - 2, 1) + text[-2:]


@register.filter
def get_item(mapping: Any, key: Any) -> Any:
    """`{{ dict|get_item:key }}`."""
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.simple_tag(takes_context=True)
def active_if(context: Any, prefix: str, css: str = "active") -> str:
    """Return `css` when the current path starts with `prefix`."""
    request = context.get("request")
    return css if request is not None and request.path.startswith(prefix) else ""


@register.simple_tag
def icon(name: str, label: str = "") -> str:
    """A Bootstrap icon; decorative unless a label is given."""
    if label:
        return format_html('<i class="bi bi-{}" role="img" aria-label="{}"></i>', name, label)
    return format_html('<i class="bi bi-{}" aria-hidden="true"></i>', name)


@register.filter
def get_field(form: Any, name: str) -> Any:
    """`{{ form|get_field:"name" }}` — a bound field by name."""
    return form[name]
