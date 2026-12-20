"""Chart data shared by every page that draws a chart (the `chart` JS module).

The server works out the figures, shares and their text, so a chart, its legend and the tables
beside it always round alike; the script only draws what it is given.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.utils.translation import gettext as _

from core.money import format_bdt, to_money

# A pie with more slices than this folds the smallest into one "N more" slice: past six,
# slices get too thin to tell apart and the palette runs out.
PIE_SLICES = 6


def rate(part: int | Decimal, whole: int | Decimal) -> Decimal | None:
    """`part` as a percentage of `whole`, one decimal; None without a base."""
    if not whole:
        return None
    return (Decimal(part) * 100 / Decimal(whole)).quantize(Decimal("0.1"), ROUND_HALF_UP)


def pie_data(items: list[tuple[str, Any]], money: bool = False) -> dict[str, Any]:
    """(label, figure) pairs as a pie for the chart script: biggest first, empty ones left out.

    Figures are counts, or amounts with `money` (sent as decimal strings, never floats, and
    written as taka in `texts`). Shares are worked out here with `rate()`.
    """
    items = sorted(((label, n) for label, n in items if n), key=lambda i: (-i[1], i[0]))
    rest = len(items) > PIE_SLICES
    if rest:
        tail = items[PIE_SLICES - 1 :]
        more = _("%(count)s more") % {"count": len(tail)}
        items = items[: PIE_SLICES - 1] + [(more, sum(n for _label, n in tail))]
    total = sum(n for _label, n in items)
    if money:
        values: list[Any] = [str(to_money(n)) for _label, n in items]
        texts = [format_bdt(n) for _label, n in items]
    else:
        values = [n for _label, n in items]
        texts = [str(n) for n in values]
    return {
        "kind": "pie",
        "labels": [label for label, _n in items],
        "values": values,
        "shares": [str(rate(n, total)) for _label, n in items],
        "texts": texts,
        "total": str(to_money(total)) if money else total,
        "rest": rest,
    }


def column_data(
    items: list[tuple[str, Any]], money: bool = False, marked: list[bool] | None = None
) -> dict[str, Any]:
    """(label, figure) pairs as upright columns for the chart script, in the given order.

    Meant for a run of periods (months), so empty ones stay in as gaps. `marked` columns are drawn
    in the accent colour (a report marks the months of the period it shows); by default only the
    last, the latest period. Amounts with `money` go as decimal strings.
    """
    if money:
        values: list[Any] = [str(to_money(n)) for _label, n in items]
        texts = [format_bdt(n) for _label, n in items]
    else:
        values = [n for _label, n in items]
        texts = [str(n) for n in values]
    if marked is None:
        marked = [i == len(items) - 1 for i in range(len(items))]
    return {
        "kind": "columns",
        "labels": [label for label, _n in items],
        "values": values,
        "texts": texts,
        "marked": marked,
    }


def chart_rows(data: dict[str, Any]) -> list[tuple[str, str]]:
    """A chart's figures as (label, text) rows, for the list kept beside it for screen readers
    and pages without JavaScript; pie rows add their share."""
    shares = data.get("shares")
    return [
        (label, f"{text} ({shares[i]}%)" if shares else text)
        for i, (label, text) in enumerate(zip(data["labels"], data["texts"], strict=True))
    ]
