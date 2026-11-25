"""`AuditedModel`: writes field diffs to the audit trail on every save (research R6)."""

from __future__ import annotations

from typing import Any

from django.db import models

from audit.constants import EXCLUDED_FIELDS


class AuditedModel(models.Model):
    """Abstract mixin. Records CREATE with initial values and UPDATE with `{field: [old, new]}`."""

    class Meta:
        abstract = True

    def _audit_fields(self) -> list[models.Field]:
        return [
            f
            for f in self._meta.concrete_fields
            if f.name not in EXCLUDED_FIELDS and not f.primary_key
        ]

    def _audit_snapshot(self) -> dict[str, Any]:
        return {f.name: getattr(self, f.attname) for f in self._audit_fields()}

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Save, then record what changed. Set `self._audit_action` to override the action."""
        from audit.services import record

        adding = self._state.adding
        before: dict[str, Any] | None = None
        if not adding and self.pk is not None:
            fields = [f.attname for f in self._audit_fields()]
            row = type(self)._base_manager.filter(pk=self.pk).values(*fields).first()
            if row is not None:
                before = {f.name: row[f.attname] for f in self._audit_fields()}
        super().save(*args, **kwargs)
        action = getattr(self, "_audit_action", None) or ("CREATE" if adding else "UPDATE")
        setattr(self, "_audit_action", None)
        after = self._audit_snapshot()
        if before is None:
            changes = {k: [None, v] for k, v in after.items() if v not in (None, "", [], {})}
        else:
            changes = {k: [before[k], v] for k, v in after.items() if before.get(k) != v}
        if action == "UPDATE" and not changes:
            return
        record(None, action, self, changes)
