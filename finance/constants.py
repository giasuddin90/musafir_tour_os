"""Finance choices."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from core.constants import PaymentMethod


class AccountKind(models.TextChoices):
    """Kind of money account; the payment method must match it."""

    CASH = "CASH", _("Cash")
    BANK = "BANK", _("Bank")
    BKASH = "BKASH", _("bKash")
    NAGAD = "NAGAD", _("Nagad")
    CARD = "CARD", _("Card")


METHOD_TO_KIND: dict[str, str] = {
    PaymentMethod.CASH: AccountKind.CASH,
    PaymentMethod.BANK_TRANSFER: AccountKind.BANK,
    PaymentMethod.BKASH: AccountKind.BKASH,
    PaymentMethod.NAGAD: AccountKind.NAGAD,
    PaymentMethod.CARD: AccountKind.CARD,
}
