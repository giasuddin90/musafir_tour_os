"""Decimal money helpers (research R13). Rounding happens once, here, when an amount is stored."""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

ZERO = Decimal("0.00")
CENT = Decimal("0.01")


def to_money(value: object) -> Decimal:
    """Convert `value` to a 2-decimal `Decimal` with ROUND_HALF_UP (never via float)."""
    if value is None or value == "":
        return ZERO
    if isinstance(value, float):
        value = repr(value)
    try:
        return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Not a money amount: {value!r}") from exc


def percent_of(amount: Decimal, rate: Decimal) -> Decimal:
    """Return `rate`% of `amount`, rounded once to the cent."""
    return to_money(Decimal(amount) * Decimal(rate) / Decimal(100))


def format_bdt(value: object, decimals: int = 2) -> str:
    """Format as Bangladeshi Taka with South-Asian grouping, e.g. ৳1,50,000.00."""
    amount = to_money(value)
    sign = "-" if amount < 0 else ""
    amount = abs(amount)
    if decimals == 0:
        whole = str(amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        frac = ""
    else:
        whole, frac = f"{amount:.2f}".split(".")
        frac = "." + frac
    last3, rest = whole[-3:], whole[:-3]
    groups: list[str] = []
    while len(rest) > 2:
        groups.insert(0, rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.insert(0, rest)
    grouped = ",".join(groups + [last3]) if groups else last3
    return f"{sign}৳{grouped}{frac}"
