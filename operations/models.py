"""Operations models (data-model.md operations, Story 7, FR on service cases and checklists)."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext as _

from audit.mixins import AuditedModel
from core.constants import Module, ServiceType
from core.models import TimeStampedModel, UUIDModel
from core.querysets import ScopedQuerySet
from core.validators import UUIDUploadTo, validate_document
from operations.constants import STAGES, CaseStatus, DocStatus, Outcome, TaskStatus


class ServiceCaseQuerySet(ScopedQuerySet):
    """OPERATIONS data level: OWN / TEAM see cases they sold *or* are assigned to."""

    scope_module = Module.OPERATIONS

    def scope_q(self, user: Any) -> Q | None:
        """Owner or assignee inside the user's people; branch level by case branch."""
        from users.services import visible_scope

        scope = visible_scope(user, self.scope_module)
        if scope.everything:
            return None
        if scope.branch_id is not None:
            return Q(branch_id=scope.branch_id)
        ids = list(scope.user_ids)
        return Q(owner_id__in=ids) | Q(assigned_to_id__in=ids)

    def open(self) -> ServiceCaseQuerySet:
        """Cases still being worked on."""
        return self.filter(status=CaseStatus.OPEN)


class ChecklistTemplate(TimeStampedModel, AuditedModel):
    """Country- and service-specific document checklist that loads onto new cases."""

    name = models.CharField(max_length=120)
    service_type = models.CharField(max_length=12, choices=ServiceType.choices)
    countries = models.ManyToManyField(
        "core.Country",
        blank=True,
        related_name="checklist_templates",
        help_text="Countries this list applies to (none = any country).",
    )
    visa_type = models.CharField(
        max_length=60, blank=True, help_text="Only for this visa type (empty = any type)."
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["service_type", "name"]

    def __str__(self) -> str:
        return self.name

    def countries_summary(self, shown: int = 3) -> str:
        """The first few country names and how many more, or "Any country" (for lists)."""
        names = [c.name for c in self.countries.all()]  # uses a prefetch when there is one
        if not names:
            return str(_("Any country"))
        if len(names) <= shown:
            return ", ".join(names)
        return str(_("%(names)s +%(count)s more")) % {
            "names": ", ".join(names[:shown]),
            "count": len(names) - shown,
        }


class ChecklistItem(models.Model):
    """One required (or optional) document of a template."""

    template = models.ForeignKey(ChecklistTemplate, on_delete=models.CASCADE, related_name="items")
    position = models.PositiveIntegerField(default=0)
    name = models.CharField(max_length=120)
    rule = models.CharField(max_length=255, blank=True)
    is_mandatory = models.BooleanField(default=True)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self) -> str:
        return self.name


class ServiceCase(UUIDModel, AuditedModel):
    """The operations case of one confirmed invoice line; follows its service line's stages."""

    number = models.CharField(max_length=30, unique=True)
    invoice_line = models.OneToOneField(
        "sales.InvoiceLine", on_delete=models.PROTECT, related_name="service_case"
    )
    service_type = models.CharField(max_length=12, choices=ServiceType.choices, db_index=True)
    customer = models.ForeignKey(
        "customers.Customer", on_delete=models.PROTECT, related_name="service_cases"
    )
    traveller = models.ForeignKey(
        "customers.Traveller",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="service_cases",
    )
    branch = models.ForeignKey(
        "company.Branch", on_delete=models.PROTECT, related_name="service_cases"
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="sold_cases"
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="assigned_cases",
    )
    title = models.CharField(max_length=255)
    stage = models.CharField(max_length=20, db_index=True)
    status = models.CharField(
        max_length=10, choices=CaseStatus.choices, default=CaseStatus.OPEN, db_index=True
    )
    outcome = models.CharField(max_length=10, choices=Outcome.choices, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    travel_date = models.DateField(null=True, blank=True, db_index=True)
    # Air ticket hold
    time_limit = models.DateTimeField(null=True, blank=True, db_index=True)
    # Visa and other document cases
    country = models.CharField(max_length=60, blank=True)
    visa_type = models.CharField(max_length=60, blank=True)
    submit_at = models.CharField(max_length=120, blank=True, help_text="VFS, embassy or partner.")
    appointment_at = models.DateTimeField(null=True, blank=True, db_index=True)
    reference = models.CharField(max_length=60, blank=True, help_text="VFS / embassy reference.")
    checklist = models.ForeignKey(
        ChecklistTemplate, null=True, blank=True, on_delete=models.SET_NULL, related_name="cases"
    )
    closed_at = models.DateTimeField(null=True, blank=True)

    objects = ServiceCaseQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["service_type", "status"], name="ops_case_type_status_idx")]

    def __str__(self) -> str:
        return self.number

    @property
    def stages(self) -> list[tuple[str, str]]:
        """Stage codes and labels of this service line."""
        return STAGES.get(self.service_type, [])

    @property
    def stage_label(self) -> str:
        """Readable stage (or outcome once decided)."""
        if self.stage == "RELEASED":
            return "Released"
        return dict(self.stages).get(self.stage, self.stage.title())

    @property
    def is_open(self) -> bool:
        """Still being worked on."""
        return self.status == CaseStatus.OPEN


class FlightSegment(TimeStampedModel):
    """One flight of an air ticket's itinerary."""

    case = models.ForeignKey(ServiceCase, on_delete=models.CASCADE, related_name="segments")
    position = models.PositiveIntegerField(default=0)
    origin = models.CharField(max_length=3)
    destination = models.CharField(max_length=3)
    flight_no = models.CharField(max_length=12)
    departs_at = models.DateTimeField(db_index=True)
    arrives_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["departs_at", "position"]
        constraints = [
            models.CheckConstraint(
                condition=Q(arrives_at__isnull=True) | Q(arrives_at__gt=models.F("departs_at")),
                name="ops_segment_arrives_after_departure",
            )
        ]

    def __str__(self) -> str:
        return f"{self.origin}-{self.destination} {self.flight_no}"


class CaseDocument(TimeStampedModel, AuditedModel):
    """A checklist document on a case: missing → received (uploaded) → verified against the original."""

    case = models.ForeignKey(ServiceCase, on_delete=models.CASCADE, related_name="documents")
    position = models.PositiveIntegerField(default=0)
    name = models.CharField(max_length=120)
    rule = models.CharField(max_length=255, blank=True)
    is_mandatory = models.BooleanField(default=True)
    status = models.CharField(max_length=10, choices=DocStatus.choices, default=DocStatus.MISSING)
    file = models.FileField(
        upload_to=UUIDUploadTo("cases"), blank=True, validators=[validate_document]
    )
    original_name = models.CharField(max_length=255, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self) -> str:
        return self.name


class CaseEvent(TimeStampedModel):
    """Activity timeline entry of a case."""

    case = models.ForeignKey(ServiceCase, on_delete=models.CASCADE, related_name="events")
    text = models.CharField(max_length=255)
    by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return self.text


class Task(TimeStampedModel, AuditedModel):
    """A to-do with a deadline, usually on a case; overdue tasks escalate to the manager."""

    case = models.ForeignKey(
        ServiceCase, null=True, blank=True, on_delete=models.CASCADE, related_name="tasks"
    )
    title = models.CharField(max_length=200)
    due_at = models.DateTimeField(db_index=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="ops_tasks"
    )
    status = models.CharField(
        max_length=6, choices=TaskStatus.choices, default=TaskStatus.OPEN, db_index=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+"
    )
    done_at = models.DateTimeField(null=True, blank=True)
    escalated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["status", "due_at"]

    def __str__(self) -> str:
        return self.title
