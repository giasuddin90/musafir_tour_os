"""CRM models (data-model.md crm)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.text import slugify

from audit.mixins import AuditedModel
from core.constants import Module
from core.models import SoftDeleteModel, TimeStampedModel, UUIDModel
from core.querysets import SoftDeleteManager, SoftDeleteQuerySet
from crm.constants import (
    AUTO_SOURCES,
    CLOSED_STAGES,
    OPEN_STAGES,
    AssignmentStrategy,
    FollowUpChannel,
    FollowUpStatus,
    LeadScore,
    LeadService,
    LeadStage,
    ScoreSource,
    SourceKind,
)


class LeadSourceQuerySet(models.QuerySet["LeadSource"]):
    """Lead sources."""

    def manual(self) -> LeadSourceQuerySet:
        """Active sources staff pick when they enter a lead by hand."""
        return self.filter(kind=SourceKind.MANUAL, is_active=True)


class LeadSource(TimeStampedModel, AuditedModel):
    """Where a lead came from (Feature Scope 007). Staff rename, add and switch off sources.

    `code` is the stable key leads point at (`Lead.source`), so it never changes once saved.
    The two system rows, WhatsApp and Messenger, have their kind as their code; that is what
    lets the database rule `crm_lead_owner_or_auto_source` see automatic sources.
    """

    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=80, unique=True)
    kind = models.CharField(max_length=10, choices=SourceKind.choices, default=SourceKind.MANUAL)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    objects = LeadSourceQuerySet.as_manager()

    class Meta:
        ordering = ["sort_order", "name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(code__regex=r"^[A-Z0-9_]+$"), name="crm_leadsource_code_format"
            ),
            models.CheckConstraint(
                condition=(Q(kind=SourceKind.MANUAL) & ~Q(code__in=AUTO_SOURCES))
                | Q(kind=SourceKind.WHATSAPP, code=SourceKind.WHATSAPP)
                | Q(kind=SourceKind.MESSENGER, code=SourceKind.MESSENGER),
                name="crm_leadsource_system_kind_matches_code",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args: Any, **kwargs: Any) -> None:
        """A new source gets a free code made from its name (`Walk in` → `WALK_IN`)."""
        if not self.code:
            self.code = self.free_code(self.name)
        super().save(*args, **kwargs)

    @classmethod
    def free_code(cls, name: str) -> str:
        """An unused code for `name`, with `_2`, `_3`… when the plain one is taken."""
        base = (slugify(name).replace("-", "_").upper() or "SOURCE")[:16]
        code, n = base, 1
        while cls.objects.filter(code=code).exists() or code in AUTO_SOURCES:
            n += 1
            code = f"{base}_{n}"
        return code

    @property
    def is_system(self) -> bool:
        """WhatsApp or Messenger: made by the inbox, never switched off."""
        return self.kind != SourceKind.MANUAL


class CampaignTag(TimeStampedModel, AuditedModel):
    """A marketing campaign a lead is tagged with (Feature Scope 007, used by row 010)."""

    name = models.CharField(max_length=60, unique=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name


class LeadQuerySet(SoftDeleteQuerySet):
    """Leads filtered by the CRM data level."""

    scope_module = Module.CRM

    def open(self) -> LeadQuerySet:
        """Leads not yet won or lost."""
        return self.filter(stage__in=OPEN_STAGES)


class Lead(UUIDModel, SoftDeleteModel, AuditedModel):
    """An enquiry worked through the pipeline."""

    customer = models.ForeignKey(
        "customers.Customer", null=True, blank=True, on_delete=models.SET_NULL, related_name="leads"
    )
    contact_name = models.CharField(max_length=150, blank=True)
    contact_phone = models.CharField(max_length=20, blank=True)
    contact_email = models.EmailField(blank=True)
    source = models.ForeignKey(
        LeadSource, to_field="code", on_delete=models.PROTECT, related_name="leads"
    )
    referral_by = models.CharField(max_length=120, blank=True)
    campaign_tag = models.ForeignKey(
        CampaignTag, null=True, blank=True, on_delete=models.SET_NULL, related_name="leads"
    )
    service = models.CharField(max_length=12, choices=LeadService.choices)
    destination = models.CharField(max_length=120, blank=True)
    travel_date = models.DateField(null=True, blank=True)
    travellers_count = models.PositiveIntegerField(null=True, blank=True)
    budget = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    stage = models.CharField(
        max_length=24, choices=LeadStage.choices, default=LeadStage.NEW, db_index=True
    )
    score = models.CharField(max_length=4, choices=LeadScore.choices, blank=True)
    score_source = models.CharField(
        max_length=10, choices=ScoreSource.choices, default=ScoreSource.MANUAL
    )
    # Null = unassigned (automatic sources only, research R25).
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="owned_leads",
    )
    branch = models.ForeignKey("company.Branch", on_delete=models.PROTECT, related_name="leads")
    assigned_at = models.DateTimeField(null=True, blank=True)
    first_response_at = models.DateTimeField(null=True, blank=True)
    loss_reason = models.ForeignKey(
        "crm.LossReason", null=True, blank=True, on_delete=models.PROTECT, related_name="leads"
    )
    loss_note = models.TextField(blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    objects = SoftDeleteManager.from_queryset(LeadQuerySet)()  # type: ignore[misc,assignment]

    all_objects = SoftDeleteManager.from_queryset(LeadQuerySet)(include_deleted=True)  # type: ignore[misc,assignment]

    class Meta:
        ordering = ["-created_at"]
        permissions = [
            ("assign_lead", "Can assign and reassign leads"),
            ("reopen_lead", "Can reopen won or lost leads"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(owner__isnull=False) | Q(source__in=AUTO_SOURCES),
                name="crm_lead_owner_or_auto_source",
            ),
            models.CheckConstraint(
                condition=~Q(stage=LeadStage.LOST) | Q(loss_reason__isnull=False),
                name="crm_lead_lost_needs_reason",
            ),
            models.CheckConstraint(
                condition=Q(budget__isnull=True) | Q(budget__gte=0),
                name="crm_lead_budget_not_negative",
            ),
            models.UniqueConstraint(
                fields=["customer", "service"],
                condition=Q(stage__in=OPEN_STAGES, customer__isnull=False, deleted_at__isnull=True),
                name="crm_lead_one_open_per_customer_service",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.display_name} · {self.get_service_display()}"

    @property
    def display_name(self) -> str:
        """Customer name once linked, else the contact name."""
        return (
            self.customer.name
            if self.customer_id
            else (self.contact_name or self.contact_phone or "—")
        )

    @property
    def is_open(self) -> bool:
        """Not won or lost."""
        return self.stage in OPEN_STAGES

    @property
    def is_closed(self) -> bool:
        """Won or lost."""
        return self.stage in CLOSED_STAGES


class LeadStageChange(TimeStampedModel):
    """History of stage and owner changes."""

    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="stage_changes")
    from_stage = models.CharField(max_length=24, choices=LeadStage.choices, blank=True)
    to_stage = models.CharField(max_length=24, choices=LeadStage.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    reason = models.CharField(max_length=60, blank=True)
    previous_owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    new_owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        ordering = ["-created_at", "-id"]


class LossReason(TimeStampedModel, AuditedModel):
    """Configurable loss reasons (FR-017)."""

    name = models.CharField(max_length=80, unique=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name


class AssignmentRule(TimeStampedModel, AuditedModel):
    """Assignment by service/branch; lowest priority number wins (research R10)."""

    name = models.CharField(max_length=100)
    priority = models.PositiveIntegerField(default=100)
    service = models.CharField(
        max_length=12, choices=LeadService.choices, blank=True, help_text="Blank = any"
    )
    branch = models.ForeignKey(
        "company.Branch",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="assignment_rules",
        help_text="Empty = any branch",
    )
    strategy = models.CharField(max_length=12, choices=AssignmentStrategy.choices)
    pool = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name="assignment_rules"
    )
    # Changed under select_for_update().
    last_assigned_index = models.PositiveIntegerField(default=0)
    response_minutes = models.PositiveIntegerField(
        null=True, blank=True, help_text="Empty = company default"
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["priority", "id"]

    def __str__(self) -> str:
        return self.name


class FollowUpQuerySet(SoftDeleteQuerySet):
    """Follow-ups filtered by the CRM data level of the assignee or of the lead's owner.

    Staff see the follow-ups assigned to them and every follow-up on their own leads, even
    one a colleague was asked to make.
    """

    scope_module = Module.CRM
    owner_lookup = "assigned_to"
    branch_lookup = "assigned_to__staff_profile__branch"

    def scope_q(self, user: Any) -> Q | None:
        """The assignee's scope, widened to follow-ups on leads the user may see."""
        own = super().scope_q(user)
        if own is None:
            return None
        lead_q = Lead.objects.all().scope_q(user)
        return own if lead_q is None else own | Q(lead__in=Lead.objects.filter(lead_q))

    def overdue(self, now: dt.datetime) -> FollowUpQuerySet:
        """Derived: pending and past due."""
        return self.filter(status=FollowUpStatus.PENDING, due_at__lt=now)


class FollowUp(SoftDeleteModel, AuditedModel):
    """A scheduled follow-up on a lead or customer."""

    lead = models.ForeignKey(
        Lead, null=True, blank=True, on_delete=models.SET_NULL, related_name="follow_ups"
    )
    customer = models.ForeignKey(
        "customers.Customer",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="follow_ups",
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="follow_ups"
    )
    due_at = models.DateTimeField(db_index=True)
    channel = models.CharField(
        max_length=10, choices=FollowUpChannel.choices, default=FollowUpChannel.CALL
    )
    note = models.TextField(blank=True)
    status = models.CharField(
        max_length=10, choices=FollowUpStatus.choices, default=FollowUpStatus.PENDING, db_index=True
    )
    reminded_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="follow_ups_created",
    )
    # When and by whom it was closed, done or cancelled (`status` says which).
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="follow_ups_completed",
    )
    outcome = models.TextField(blank=True)

    objects = SoftDeleteManager.from_queryset(FollowUpQuerySet)()  # type: ignore[misc,assignment]

    all_objects = SoftDeleteManager.from_queryset(FollowUpQuerySet)(include_deleted=True)  # type: ignore[misc,assignment]  # noqa: E501

    class Meta:
        ordering = ["due_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(lead__isnull=False) | Q(customer__isnull=False),
                name="crm_followup_lead_or_customer",
            )
        ]

    def __str__(self) -> str:
        return f"Follow-up {self.due_at:%d %b %H:%M}"

    def is_overdue(self, now: dt.datetime) -> bool:
        """Derived overdue flag for one follow-up."""
        return self.status == FollowUpStatus.PENDING and self.due_at < now
