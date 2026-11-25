"""Conversation querysets: derived inbox fields and visibility (data-model.md Conversation, research R25)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.db import models
from django.db.models import Count, F, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from core.constants import Module

EPOCH = dt.datetime(2000, 1, 1, tzinfo=dt.UTC)


def _open_lead_qs() -> Any:
    from crm.constants import OPEN_STAGES
    from crm.models import Lead

    return Lead.objects.filter(
        customer=OuterRef("customer"), stage__in=OPEN_STAGES, deleted_at__isnull=True
    ).order_by("-created_at")


class ConversationQuerySet(models.QuerySet):
    """Adds owner, last message, reply window and unread count without storing them."""

    def with_owner(self) -> ConversationQuerySet:
        """Annotate `derived_owner_id`, `lead_id` and `lead_stage`."""
        lead_qs = _open_lead_qs()
        return self.annotate(
            lead_id=Subquery(lead_qs.values("pk")[:1]),
            lead_stage=Subquery(lead_qs.values("stage")[:1]),
            derived_owner_id=Coalesce(
                Subquery(lead_qs.filter(owner__isnull=False).values("owner")[:1]),
                F("customer__owner"),
                output_field=models.BigIntegerField(),
            ),
        )

    def with_inbox_fields(self, user: Any) -> ConversationQuerySet:
        """Annotate everything the inbox list shows for `user`."""
        from messaging.constants import Direction
        from messaging.models import ConversationRead, Interaction

        qs = self if "derived_owner_id" in self.query.annotations else self.with_owner()
        newest = Interaction.objects.filter(conversation=OuterRef("pk")).order_by(
            "-occurred_at", "-id"
        )
        inbound = newest.filter(direction=Direction.INBOUND)
        read_at = ConversationRead.objects.filter(
            conversation=OuterRef("conversation"), user=user
        ).values("last_read_at")[:1]
        unread = (
            Interaction.objects.filter(conversation=OuterRef("pk"), direction=Direction.INBOUND)
            .filter(
                created_at__gt=Coalesce(
                    Subquery(read_at), Value(EPOCH), output_field=models.DateTimeField()
                )
            )
            .order_by()
            .values("conversation")
            .annotate(c=Count("pk"))
            .values("c")
        )
        return qs.annotate(
            last_message_at=Subquery(newest.values("occurred_at")[:1]),
            last_message_preview=Subquery(newest.values("body")[:1]),
            last_message_direction=Subquery(newest.values("direction")[:1]),
            last_inbound_at=Subquery(inbound.values("occurred_at")[:1]),
            unread_count=Coalesce(Subquery(unread), Value(0), output_field=models.IntegerField()),
        )

    def visible_to(self, user: Any) -> ConversationQuerySet:
        """Own/team/branch/company like leads, plus unassigned ones for pick-up users (FR-019e)."""
        from users.services import visible_scope

        if user is None or not user.is_authenticated:
            return self.none()
        qs = self if "derived_owner_id" in self.query.annotations else self.with_owner()
        scope = visible_scope(user, Module.CRM)
        if scope.everything:
            return qs
        if scope.branch_id is not None:
            cond = Q(branch_id=scope.branch_id)
        else:
            cond = Q(derived_owner_id__in=list(scope.user_ids))
        if user.has_perm("messaging.view_unassigned_conversation"):
            cond |= Q(derived_owner_id__isnull=True)
        return qs.filter(cond)

    def window_open_q(self, now: dt.datetime | None = None) -> Q:
        """Q for conversations whose reply window is open (needs `with_inbox_fields`)."""
        from messaging.constants import REPLY_WINDOW_HOURS

        now = now or timezone.now()
        return Q(last_inbound_at__gt=now - dt.timedelta(hours=REPLY_WINDOW_HOURS))
