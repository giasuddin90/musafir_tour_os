"""Log filter that redacts passport and NID numbers (research R5, Constitution VI)."""

import logging
import re

# Passports: 1–2 letters followed by 6–9 digits (Bangladesh: two letters + seven digits).
PASSPORT_RE = re.compile(r"\b[A-Z]{1,2}\d{6,9}\b")
# Bangladesh NID: 10, 13 or 17 digits.
NID_RE = re.compile(r"\b(?:\d{17}|\d{13}|\d{10})\b")


def redact(text: str) -> str:
    """Replace passport and NID numbers in `text` with a fixed marker."""
    return NID_RE.sub("[REDACTED-ID]", PASSPORT_RE.sub("[REDACTED-ID]", text))


class RedactIdentityFilter(logging.Filter):
    """Rewrite every log record so identity numbers never reach a handler."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Format the message once, redact it, and drop the original arguments."""
        try:
            message = record.getMessage()
        except Exception:  # pragma: no cover - malformed log call
            message = str(record.msg)
        record.msg = redact(message)
        record.args = None
        return True
