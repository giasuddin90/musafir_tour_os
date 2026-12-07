"""User services: data scope, sign-in lockout, password reset (contracts/services.md users.services)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.utils import timezone
from django.utils.translation import gettext as _

from audit.constants import AuditAction
from audit.services import record
from core.constants import DataLevel
from core.exceptions import DomainError

LOCK_FAILURES = 10
LOCK_WINDOW_SECONDS = 15 * 60


@dataclass(frozen=True)
class DataScope:
    """What a user sees in a module: everything, one branch, or a set of owners."""

    level: str
    user_ids: frozenset[int] = field(default_factory=frozenset)
    branch_id: int | None = None

    @property
    def everything(self) -> bool:
        """True for company-wide access."""
        return self.level == DataLevel.COMPANY


def data_level(user: Any, module: str) -> str:
    """Return the user's data level for `module` (super admin: COMPANY; no scope row: OWN)."""
    if user.is_superuser:
        return DataLevel.COMPANY
    cache_attr = "_data_levels"
    levels: dict[str, str] | None = getattr(user, cache_attr, None)
    if levels is None:
        levels = {}
        if user.role_id:
            from users.models import RoleModuleScope

            levels = dict(
                RoleModuleScope.objects.filter(role_id=user.role_id).values_list(
                    "module", "data_level"
                )
            )
        setattr(user, cache_attr, levels)
    return levels.get(module, DataLevel.OWN)


def team_user_ids(user: Any) -> set[int]:
    """The user plus everyone who reports to them, at any depth (cached per request)."""
    cached: set[int] | None = getattr(user, "_team_ids", None)
    if cached is not None:
        return cached
    from users.models import StaffProfile

    team = {user.pk}
    frontier = {user.pk}
    while frontier:
        reports = set(
            StaffProfile.objects.filter(reports_to_id__in=frontier).values_list(
                "user_id", flat=True
            )
        )
        frontier = reports - team
        team |= reports
    user._team_ids = team
    return team


def visible_scope(user: Any, module: str) -> DataScope:
    """Return the data scope `visible_to(user)` applies for `module` (research R3)."""
    level = data_level(user, module)
    if level == DataLevel.COMPANY:
        return DataScope(level)
    if level == DataLevel.BRANCH:
        branch = user.branch
        if branch is not None:
            return DataScope(level, branch_id=branch.pk)
        return DataScope(DataLevel.OWN, user_ids=frozenset({user.pk}))
    if level == DataLevel.TEAM:
        return DataScope(level, user_ids=frozenset(team_user_ids(user)))
    return DataScope(DataLevel.OWN, user_ids=frozenset({user.pk}))


def _lock_key(email: str, ip: str | None) -> str:
    return f"signin-fail:{email.strip().lower()}:{ip or '-'}"


def register_failed_sign_in(email: str, ip: str | None) -> bool:
    """Count a failed sign-in; return True when the email + IP is now locked."""
    key = _lock_key(email, ip)
    failures: list[float] = cache.get(key, [])
    now = timezone.now().timestamp()
    failures = [t for t in failures if now - t < LOCK_WINDOW_SECONDS] + [now]
    cache.set(key, failures, LOCK_WINDOW_SECONDS)
    return len(failures) >= LOCK_FAILURES


def is_sign_in_locked(email: str, ip: str | None) -> bool:
    """True after 10 failures in 15 minutes for this email + IP (FR-004)."""
    failures: list[float] = cache.get(_lock_key(email, ip), [])
    now = timezone.now().timestamp()
    return len([t for t in failures if now - t < LOCK_WINDOW_SECONDS]) >= LOCK_FAILURES


def clear_failed_sign_ins(email: str, ip: str | None) -> None:
    """Forget failures after a successful sign-in."""
    cache.delete(_lock_key(email, ip))


def sign_in_greeting() -> str:
    """Greeting for the sign-in page by local (Asia/Dhaka) time: morning 05-12, afternoon 12-17."""
    hour = timezone.localtime().hour
    if 5 <= hour < 12:
        return _("Good morning")
    if 12 <= hour < 17:
        return _("Good afternoon")
    return _("Good evening")


def end_sessions(user: Any, keep_session_key: str | None = None) -> int:
    """End every session of `user` except `keep_session_key`; return how many ended."""
    ended = 0
    for session in Session.objects.filter(expire_date__gt=timezone.now()).iterator():
        data = session.get_decoded()
        if (
            str(data.get("_auth_user_id")) == str(user.pk)
            and session.session_key != keep_session_key
        ):
            session.delete()
            ended += 1
    return ended


def reset_password(target: Any, new_password: str, by_user: Any) -> None:
    """Super admin sets a new password; the user's sessions end; audited without the password."""
    if not (by_user.is_superuser and by_user.has_perm("users.reset_password")):
        raise DomainError("FORBIDDEN", "Only the super admin can reset passwords.", 403)
    target.set_password(new_password)
    target.save(update_fields=["password", "updated_at"])
    end_sessions(target)
    record(by_user, AuditAction.PASSWORD_RESET, target)


def change_own_password(
    user: Any, current: str, new_password: str, keep_session_key: str | None
) -> None:
    """User changes their own password (current password required); other sessions end."""
    if not user.check_password(current):
        raise DomainError("WRONG_PASSWORD", "Your current password is not correct.")
    user.set_password(new_password)
    user.save(update_fields=["password", "updated_at"])
    end_sessions(user, keep_session_key=keep_session_key)
    record(user, AuditAction.PASSWORD_CHANGED, user)


def can_deactivate(user: Any) -> list[str]:
    """Reasons the user cannot be deactivated yet (open leads, follow-ups, drafts, refunds)."""
    from django.apps import apps

    reasons: list[str] = []
    checks = [
        (
            "crm.Lead",
            {
                "owner": user,
                "stage__in": [
                    "NEW",
                    "CONTACTED",
                    "REQUIREMENT_COLLECTED",
                    "QUALIFIED",
                    "OFFER_SENT",
                    "FOLLOW_UP",
                ],
            },
            "open leads",
        ),
        ("crm.FollowUp", {"assigned_to": user, "status": "PENDING"}, "pending follow-ups"),
        ("sales.Invoice", {"owner": user, "state": "DRAFT"}, "draft invoices"),
        (
            "sales.LineRefund",
            {"requested_by": user, "status": "REQUESTED"},
            "refunds awaiting approval",
        ),
    ]
    for label, filters, text in checks:
        try:
            model = apps.get_model(label)
        except LookupError:
            continue
        count = model.objects.filter(**filters).count()
        if count:
            reasons.append(f"{count} {text}")
    return reasons


def active_users_with_perm(perm: str, branch: Any = None) -> list[Any]:
    """Active users holding `app_label.codename` (optionally in one branch), for notifications."""
    app_label, codename = perm.split(".")
    User = get_user_model()
    qs = User.objects.filter(is_active=True).filter(
        role__group__permissions__codename=codename,
        role__group__permissions__content_type__app_label=app_label,
    )
    if branch is not None:
        qs = qs.filter(staff_profile__branch=branch)
    supers = User.objects.filter(is_active=True, is_superuser=True)
    return list({u.pk: u for u in list(qs.distinct()) + list(supers)}.values())
