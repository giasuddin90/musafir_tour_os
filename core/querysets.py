"""Shared querysets: soft delete and the data-level filter `visible_to(user)` (research R3)."""

from __future__ import annotations

from typing import Any, Self

from django.db import models
from django.db.models import Q


class ScopedQuerySet(models.QuerySet):
    """QuerySet whose rows are filtered by the user's data level for `scope_module`.

    Subclasses set `scope_module` (a `core.constants.Module` value) and may override
    `owner_lookup` / `branch_lookup` when the owner or branch lives on a related row.
    """

    scope_module: str = ""
    owner_lookup: str = "owner"
    branch_lookup: str = "branch"

    def scope_q(self, user: Any) -> Q | None:
        """Return the Q object for the user's scope, or None when the user sees everything."""
        from users.services import visible_scope

        scope = visible_scope(user, self.scope_module)
        if scope.everything:
            return None
        if scope.branch_id is not None:
            return Q(**{f"{self.branch_lookup}_id": scope.branch_id})
        return Q(**{f"{self.owner_lookup}_id__in": list(scope.user_ids)})

    def visible_to(self, user: Any) -> Self:
        """Rows the user may see; anything else behaves as if it did not exist (404)."""
        if user is None or not user.is_authenticated:
            return self.none()
        q = self.scope_q(user)
        return self if q is None else self.filter(q)


class SoftDeleteQuerySet(ScopedQuerySet):
    """QuerySet with helpers for soft-deleted rows."""

    def alive(self) -> Self:
        """Rows that are not soft-deleted."""
        return self.filter(deleted_at__isnull=True)

    def deleted(self) -> Self:
        """Rows that are soft-deleted."""
        return self.filter(deleted_at__isnull=False)


class SoftDeleteManager(models.Manager):
    """Default manager hides soft-deleted rows; `include_deleted=True` shows them all.

    Use `SoftDeleteManager.from_queryset(MyQuerySet)()` to combine it with a model's queryset.
    """

    def __init__(self, include_deleted: bool = False) -> None:
        super().__init__()
        self.include_deleted = include_deleted

    def get_queryset(self) -> Any:
        """Return the queryset, without soft-deleted rows unless `include_deleted`."""
        qs = super().get_queryset()
        return qs if self.include_deleted else qs.filter(deleted_at__isnull=True)
