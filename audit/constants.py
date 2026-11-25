"""Audit actions (data-model.md AuditEntry.action)."""

from django.db import models
from django.utils.translation import gettext_lazy as _


class AuditAction(models.TextChoices):
    """What happened."""

    CREATE = "CREATE", _("Create")
    UPDATE = "UPDATE", _("Update")
    DELETE = "DELETE", _("Delete")
    RESTORE = "RESTORE", _("Restore")
    APPROVE = "APPROVE", _("Approve")
    SIGN_IN = "SIGN_IN", _("Sign in")
    SIGN_IN_FAILED = "SIGN_IN_FAILED", _("Sign-in failed")
    SIGN_OUT = "SIGN_OUT", _("Sign out")
    PASSWORD_RESET = "PASSWORD_RESET", _("Password reset by super admin")
    PASSWORD_CHANGED = "PASSWORD_CHANGED", _("Password changed by user")
    EXPORT = "EXPORT", _("Export")
    MERGE = "MERGE", _("Merge")
    CONFIRM = "CONFIRM", _("Confirm")
    REISSUE = "REISSUE", _("Reissue")
    REFUND_REQUEST = "REFUND_REQUEST", _("Refund requested")
    REFUND_APPROVE = "REFUND_APPROVE", _("Refund approved")
    REFUND_REJECT = "REFUND_REJECT", _("Refund rejected")
    CANCEL = "CANCEL", _("Cancel")


MASKED_FIELDS = frozenset({"passport_number", "nid_number"})
EXCLUDED_FIELDS = frozenset(
    {"created_at", "updated_at", "password", "last_login", "deleted_at", "deleted_by"}
)
