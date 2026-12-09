"""Signed share-link tokens for documents customers open without signing in (`/s/<kind>/…`).

One signer for every app, so invoices, receipts, refund notes and vouchers share the salt and
the expiry rule. A token names its kind, so a receipt token never opens a voucher.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.conf import settings
from django.core import signing

SALT = "musafir.share"


def sign(kind: str, pk: Any) -> str:
    """A timestamped token for document `pk` of `kind` (one letter: i, r, n, v)."""
    return signing.TimestampSigner(salt=SALT).sign(f"{kind}:{pk}")


def unsign(kind: str, token: str) -> str | None:
    """The document id inside a valid token of `kind`, or None (bad, other kind, or expired)."""
    try:
        value = signing.TimestampSigner(salt=SALT).unsign(
            token, max_age=dt.timedelta(days=settings.SHARE_LINK_MAX_AGE_DAYS)
        )
    except signing.BadSignature:  # also raised for expired tokens
        return None
    prefix, _sep, pk = value.partition(":")
    return pk if prefix == kind and pk else None


def url(kind: str, pk: Any) -> str:
    """The absolute share link."""
    return f"{settings.SITE_BASE_URL}/s/{kind}/{sign(kind, pk)}/"
