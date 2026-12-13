"""Company services (contracts/services.md company.services)."""

from __future__ import annotations

import string
from dataclasses import dataclass
from typing import Any

from django.core.cache import cache

from company.constants import ALLOWED_PLACEHOLDERS
from company.models import (
    Branch,
    CompanyProfile,
    CompanySettings,
    MessageTemplate,
    placeholders_in,
)
from core.exceptions import DomainError

SETTINGS_CACHE_KEY = "company:settings"


@dataclass(frozen=True)
class RenderedMessage:
    """A template filled in for one customer."""

    template: MessageTemplate
    subject: str
    body: str
    whatsapp_template_name: str
    params: list[str]


def get_settings() -> CompanySettings:
    """Return the company settings (cached; the cache is cleared when they are saved)."""
    value = cache.get(SETTINGS_CACHE_KEY)
    if value is None:
        value = CompanySettings.load()
        cache.set(SETTINGS_CACHE_KEY, value, 300)
    return value  # type: ignore[no-any-return]


def clear_settings_cache() -> None:
    """Forget the cached settings (called after the preferences screen saves)."""
    cache.delete(SETTINGS_CACHE_KEY)


def get_profile() -> CompanyProfile:
    """Return the company profile."""
    return CompanyProfile.load()  # type: ignore[no-any-return]


def default_branch() -> Branch | None:
    """The head office: the first active branch set up, for staff and channels with no branch.

    Owners and super admins often have no staff profile, so they have no branch of their own.
    """
    return Branch.objects.filter(is_active=True).order_by("id").first()


def branch_name(pk: int) -> str:
    """A branch's name for a filter chip, or "" when there is no such branch."""
    branch = Branch.objects.filter(pk=pk).first()
    return branch.name if branch else ""


class _SafeDict(dict[str, Any]):
    def __missing__(self, key: str) -> str:
        return ""


def render_template(key: str, channel: str, context: dict[str, Any]) -> RenderedMessage:
    """Fill the active template for `key` and `channel`; refuse placeholders the key lacks."""
    template = MessageTemplate.objects.filter(key=key, channel=channel, is_active=True).first()
    if template is None:
        raise DomainError("TEMPLATE_MISSING", f"No active {channel} template for {key}.")
    allowed = ALLOWED_PLACEHOLDERS.get(key, frozenset())
    used = placeholders_in(template.body) | placeholders_in(template.subject)
    if used - allowed:
        raise DomainError("TEMPLATE_INVALID", "The template uses placeholders this message lacks.")
    values = _SafeDict({k: "" if v is None else str(v) for k, v in context.items() if k in allowed})
    values.setdefault("company", get_profile().name)
    ordered = [name for _lit, name, _s, _c in string.Formatter().parse(template.body) if name]
    return RenderedMessage(
        template=template,
        subject=template.subject.format_map(values),
        body=template.body.format_map(values),
        whatsapp_template_name=template.whatsapp_template_name,
        params=[values[name] for name in ordered],
    )
