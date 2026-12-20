"""Small template helpers shared by every app."""

from typing import Any

from django import template
from django.utils import timezone
from django.utils.dateformat import format as date_format
from django.utils.html import format_html
from django.utils.translation import gettext as _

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


@register.simple_tag(takes_context=True)
def page_query(context: Any, param: str, number: Any) -> str:
    """The current query string with `param` set to `number` (`?show=x&dues_page=2`).

    Lets one page carry more than one paginated list, each with its own page parameter.
    """
    params = context["request"].GET.copy()
    params[param] = number
    return "?" + params.urlencode()


@register.simple_tag
def icon(name: str, label: str = "") -> str:
    """A Bootstrap icon; decorative unless a label is given."""
    if label:
        return format_html('<i class="bi bi-{}" role="img" aria-label="{}"></i>', name, label)
    return format_html('<i class="bi bi-{}" aria-hidden="true"></i>', name)


@register.filter
def initials(value: Any) -> str:
    """`Rafiq Ahmed` → `RA` (first letters of the first two words, for avatars)."""
    words = str(value or "").replace("@", " ").split()
    letters = "".join(word[0] for word in words[:2] if word[0].isalpha()).upper()
    return letters or "#"


CHANNEL_ICONS = {
    "WHATSAPP": "whatsapp",
    "MESSENGER": "messenger",
    "PHONE": "telephone",
    "CALL": "telephone",
    "WALK_IN": "shop",
    "WEBSITE": "globe2",
    "INSTAGRAM": "instagram",
    "EMAIL": "envelope",
    "REFERRAL": "people",
    "MEETING": "calendar-event",
    "NOTE": "sticky",
}

SERVICE_ICONS = {
    "AIR_TICKET": "airplane",
    "VISA": "passport",
    "TOUR": "map",
    "HOTEL": "building",
    "HAJJ_UMRAH": "moon-stars",
    "MEDICAL": "heart-pulse",
    "STUDY": "mortarboard",
    "CORPORATE": "briefcase",
}


# Same icons as the sidebar entry each alert belongs to (core.constants.NotificationKind).
KIND_ICONS = {
    "FOLLOW_UP_DUE": "alarm",
    "FOLLOW_UP_OVERDUE": "alarm",
    "LEAD_ASSIGNED": "person-plus",
    "LEAD_REASSIGNED": "arrow-left-right",
    "UNASSIGNED_LEAD": "funnel",
    "NEW_MESSAGE": "chat-dots",
    "PASSPORT_EXPIRY": "passport",
    "INVOICE_OVERDUE": "receipt",
    "REFUND_AWAITING_APPROVAL": "arrow-counterclockwise",
    "VENDOR_DUE": "hourglass-split",
    "VENDOR_COST_MISSING": "building",
    "MESSAGE_FAILED": "exclamation-triangle",
    "LEAVE_REQUESTED": "calendar-minus",
    "LEAVE_DECIDED": "calendar-check",
    "PAYSLIP_READY": "cash-stack",
    "TASK_ASSIGNED": "check2-square",
    "TASK_OVERDUE": "check2-square",
    "TICKET_TIME_LIMIT": "airplane",
    "INVESTOR_STATEMENT": "piggy-bank",
    "LOAN_INSTALMENT_DUE": "bank",
}


@register.filter
def chat_time(value: Any) -> str:
    """Inbox-style time: `08:42` today, `Yesterday`, then `20 Nov`."""
    if not value:
        return ""
    local = timezone.localtime(value)
    days = (timezone.localdate() - local.date()).days
    if days <= 0:
        return date_format(local, "H:i")
    if days == 1:
        return _("Yesterday")
    return date_format(local, "j M")


@register.filter
def short_age(value: Any) -> str:
    """How long ago, compactly: `5m`, `2h`, `3d`, then `20 Nov`."""
    if not value:
        return ""
    seconds = max((timezone.now() - value).total_seconds(), 0)
    if seconds < 3600:
        return f"{max(int(seconds // 60), 1)}m"
    if seconds < 86400:
        return f"{int(seconds // 3600)}h"
    if seconds < 86400 * 7:
        return f"{int(seconds // 86400)}d"
    return date_format(timezone.localtime(value), "j M")


@register.filter
def chat_day(value: Any) -> str:
    """Day separator in a chat: `Today`, `Yesterday`, else `21 Nov 2026`."""
    if not value:
        return ""
    local = timezone.localtime(value)
    days = (timezone.localdate() - local.date()).days
    if days <= 0:
        return _("Today")
    if days == 1:
        return _("Yesterday")
    return date_format(local, "j M Y")


@register.filter
def channel_icon(value: Any) -> str:
    """`WHATSAPP` → `whatsapp`: the Bootstrap icon for a lead source or message channel."""
    return CHANNEL_ICONS.get(str(value or "").upper(), "chat-dots")


@register.filter
def service_icon(value: Any) -> str:
    """`AIR_TICKET` → `airplane`: the Bootstrap icon for a lead service."""
    return SERVICE_ICONS.get(str(value or "").upper(), "suitcase")


@register.filter
def kind_icon(value: Any) -> str:
    """`INVOICE_OVERDUE` → `receipt`: the Bootstrap icon for a notification kind."""
    return KIND_ICONS.get(str(value or "").upper(), "bell")


@register.filter
def digits(value: Any) -> str:
    """`+880 1712-000` → `8801712000` (for `tel:` and wa.me links)."""
    return "".join(ch for ch in str(value or "") if ch.isdigit())


@register.filter
def get_field(form: Any, name: str) -> Any:
    """`{{ form|get_field:"name" }}` — a bound field by name (None when the form has no such field)."""
    try:
        return form[name]
    except KeyError:
        return None


@register.filter
def split(value: Any, sep: str = " ") -> list[str]:
    """`{{ "a b c"|split }}` — a list of words (for looping over field names)."""
    return str(value).split(sep or None)
