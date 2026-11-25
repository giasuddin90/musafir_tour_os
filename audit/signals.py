"""Sign-in, sign-out and failed sign-in are audited (FR-005)."""

from typing import Any

from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from audit.constants import AuditAction
from audit.services import record


@receiver(user_logged_in)
def on_sign_in(sender: Any, request: Any, user: Any, **kwargs: Any) -> None:
    """Record a successful sign-in."""
    record(user, AuditAction.SIGN_IN, user, request=request)


@receiver(user_logged_out)
def on_sign_out(sender: Any, request: Any, user: Any, **kwargs: Any) -> None:
    """Record a sign-out."""
    if user is not None:
        record(user, AuditAction.SIGN_OUT, user, request=request)


@receiver(user_login_failed)
def on_sign_in_failed(
    sender: Any, credentials: dict[str, Any], request: Any = None, **kwargs: Any
) -> None:
    """Record a failed sign-in with the email tried (never the password)."""
    email = str(credentials.get("username") or credentials.get("email") or "")
    record(
        None,
        AuditAction.SIGN_IN_FAILED,
        f"Sign-in failed for {email}",
        {"email": email},
        request=request,
    )
