"""`bdt` filter: ৳1,50,000.00 (FR-080, research R13)."""

from django import template

from core.money import format_bdt

register = template.Library()


@register.filter(name="bdt")
def bdt(value: object, decimals: int = 2) -> str:
    """Format a Decimal as Bangladeshi Taka; `bdt:0` drops the paisa."""
    if value is None or value == "":
        return ""
    return format_bdt(value, int(decimals))
