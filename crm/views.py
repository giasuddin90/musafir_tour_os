"""CRM pages (contracts/routes.md CRM): list, board, manual entry, detail, follow-ups."""

from __future__ import annotations

import datetime as dt

from typing import Any

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, Q
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import ListView

from core.constants import PAGE_SIZE
from core.exceptions import DomainError
from core.mixins import ModulePermissionRequiredMixin
from crm import services
from crm.constants import OPEN_STAGES, LeadScore, LeadService, LeadStage
from crm.forms import (
    AssignForm,
    FollowUpDoneForm,
    FollowUpForm,
    LeadEditForm,
    ManualLeadForm,
    MoveStageForm,
)
from crm.models import FollowUp, Lead, LeadSource, LossReason


def scoped_lead(request: HttpRequest, pk: Any) -> Lead:
    """A lead inside the user's scope, else 404."""
    return get_object_or_404(Lead.objects.visible_to(request.user), pk=pk)


def filter_leads(qs: Any, params: Any, user: Any) -> Any:
    """Apply list/board filters: stage, score, source, service, owner, branch, overdue, q."""
    for field in ("stage", "score", "source", "service", "branch"):
        value = params.get(field)
        if value:
            qs = qs.filter(**{field: value})
    owner = params.get("owner")
    if owner == "me":
        qs = qs.filter(owner=user)
    elif owner == "none":
        qs = qs.filter(owner__isnull=True)
    elif owner:
        qs = qs.filter(owner_id=owner)
    if params.get("overdue"):
        qs = qs.filter(
            follow_ups__status="PENDING", follow_ups__due_at__lt=timezone.now()
        ).distinct()
    q = (params.get("q") or "").strip()
    if q:
        qs = qs.filter(
            Q(contact_name__icontains=q)
            | Q(contact_phone__icontains=q)
            | Q(customer__name__icontains=q)
            | Q(customer__primary_phone__icontains=q.lstrip("0"))
            | Q(destination__icontains=q)
        )
    return qs


class LeadFilterContext:
    """Shared filter choices for the list and board."""

    request: HttpRequest

    def score_tabs(self) -> list[dict[str, Any]]:
        """All / Hot / Warm / Cold tabs with counts under the other active filters."""
        params = self.request.GET.copy()
        current = params.pop("score", [""])[0]
        params.pop("page", None)
        params.pop("lead", None)
        base = filter_leads(
            Lead.objects.visible_to(self.request.user), params, self.request.user
        ).filter(stage__in=OPEN_STAGES)
        counts = dict(base.order_by().values_list("score").annotate(n=Count("pk")))
        tabs = [
            {
                "label": _("All"),
                "count": sum(counts.values()),
                "query": params.urlencode(),
                "active": not current,
            }
        ]
        for value, label in LeadScore.choices:
            query = params.copy()
            query["score"] = value
            tabs.append(
                {
                    "label": label,
                    "count": counts.get(value, 0),
                    "query": query.urlencode(),
                    "active": current == value,
                }
            )
        return tabs

    def filter_context(self) -> dict[str, Any]:
        """Choices for the filter bar."""
        from django.contrib.auth import get_user_model

        params = self.request.GET.copy()
        for key in ("page", "lead"):
            params.pop(key, None)
        return {
            "score_tabs": self.score_tabs(),
            "filter_qs": params.urlencode(),
            "open_total": Lead.objects.visible_to(self.request.user)
            .filter(stage__in=OPEN_STAGES)
            .count(),
            "stages": LeadStage.choices,
            "scores": LeadScore.choices,
            "sources": LeadSource.objects.values_list("code", "name"),
            "services": LeadService.choices,
            "owners": get_user_model()
            .objects.filter(is_active=True, owned_leads__isnull=False)
            .distinct(),
        }


class LeadListView(ModulePermissionRequiredMixin, LeadFilterContext, ListView):
    """List view with filters and search."""

    permission_required = "crm.view_lead"
    template_name = "crm/lead_list.html"
    paginate_by = PAGE_SIZE

    def get_queryset(self) -> Any:
        """Scoped and filtered leads."""
        qs = Lead.objects.visible_to(self.request.user).select_related(
            "customer", "owner", "branch", "source"
        )
        return filter_leads(qs, self.request.GET, self.request.user).order_by("-created_at")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Filters and the lead shown in the side panel (`?lead=`, else the first row)."""
        context = {**super().get_context_data(**kwargs), **self.filter_context()}
        rows = list(context["page_obj"])
        wanted = self.request.GET.get("lead")
        selected = next((lead for lead in rows if str(lead.pk) == wanted), None)
        if selected is None and wanted:
            selected = self.get_queryset().filter(pk=wanted).first() if is_uuid(wanted) else None
        selected = selected or (rows[0] if rows else None)
        if selected is not None:
            context.update(
                selected=selected,
                selected_steps=stage_steps(selected),
                selected_activity=lead_activity(selected),
                scores=LeadScore.choices,
            )
        return context


def is_uuid(value: str) -> bool:
    """True for a UUID string (so a bad `?lead=` never reaches the database)."""
    import uuid

    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


def lead_activity(lead: Lead, limit: int = 5) -> list[dict[str, Any]]:
    """Newest messages and stage changes for the lead panel, newest first."""
    from messaging.models import Interaction

    rows: list[dict[str, Any]] = [
        {
            "at": m.occurred_at,
            "text": m.body or m.get_message_type_display(),
            "channel": m.get_channel_display(),
            "inbound": m.direction == "INBOUND",
        }
        for m in Interaction.objects.filter(lead=lead).order_by("-occurred_at")[:limit]
    ]
    for change in lead.stage_changes.order_by("-created_at")[:limit]:
        if change.from_stage == change.to_stage:
            continue
        text = (
            _("Lead created")
            if not change.from_stage
            else _("Moved to %(stage)s") % {"stage": change.get_to_stage_display()}
        )
        rows.append({"at": change.created_at, "text": text, "channel": "", "inbound": False})
    return sorted(rows, key=lambda row: row["at"], reverse=True)[:limit]


class LeadBoardView(ModulePermissionRequiredMixin, LeadFilterContext, View):
    """Kanban by stage (open stages + won/lost of the last 30 days)."""

    permission_required = "crm.view_lead"

    def get(self, request: HttpRequest) -> HttpResponse:
        """Columns of lead cards."""
        qs = filter_leads(
            Lead.objects.visible_to(request.user).select_related("customer", "owner", "source"),
            request.GET,
            request.user,
        )
        recent = timezone.now() - dt.timedelta(days=30)
        qs = qs.filter(Q(stage__in=OPEN_STAGES) | Q(closed_at__gte=recent)).order_by("-created_at")[
            :500
        ]
        columns: dict[str, list[Lead]] = {stage: [] for stage, _label in LeadStage.choices}
        for lead in qs:
            columns[lead.stage].append(lead)
        context = {
            "columns": [
                (stage, label, columns[stage], sum(lead.budget or 0 for lead in columns[stage]))
                for stage, label in LeadStage.choices
            ],
            "shown": sum(len(leads) for leads in columns.values()),
            "loss_reasons": LossReason.objects.filter(is_active=True),
            **self.filter_context(),
        }
        return render(request, "crm/lead_board.html", context)


class LeadCreateView(ModulePermissionRequiredMixin, View):
    """Quick manual entry with live duplicate check."""

    permission_required = "crm.add_lead"

    def get(self, request: HttpRequest) -> HttpResponse:
        """Empty form."""
        return render(
            request, "crm/lead_form.html", {"form": ManualLeadForm(initial=request.GET.dict())}
        )

    def post(self, request: HttpRequest) -> HttpResponse:
        """Create and open the lead."""
        form = ManualLeadForm(request.POST)
        if form.is_valid():
            try:
                lead = services.create_manual_lead(form.cleaned_data, request.user)
            except DomainError as err:
                form.add_error(None, err.message)
            else:
                messages.success(request, _("Lead created."))
                return redirect("crm:lead-detail", pk=lead.pk)
        return render(request, "crm/lead_form.html", {"form": form})


class LeadDetailView(ModulePermissionRequiredMixin, View):
    """Requirement, timeline, follow-ups, invoices and customer balance."""

    permission_required = "crm.view_lead"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Lead page."""
        lead = scoped_lead(request, pk)
        from messaging.models import Interaction

        timeline = (
            Interaction.objects.filter(
                Q(lead=lead) | Q(customer=lead.customer, conversation__isnull=False)
                if lead.customer_id
                else Q(lead=lead)
            )
            .select_related("author")
            .prefetch_related("attachments")
            .order_by("-occurred_at", "-id")[:50]
        )
        context: dict[str, Any] = {
            "lead": lead,
            "timeline": timeline,
            "history": lead.stage_changes.select_related(
                "changed_by", "previous_owner", "new_owner"
            )[:30],
            "follow_ups": lead.follow_ups.select_related("assigned_to").order_by(
                "status", "due_at"
            ),
            "move_form": MoveStageForm(initial={"to_stage": lead.stage}),
            "assign_form": AssignForm(initial={"user": lead.owner_id}),
            "follow_up_form": FollowUpForm(initial={"assigned_to": request.user.pk}),
            "now": timezone.now(),
            "panels": lead_panels(lead, request.user),
            "stage_steps": stage_steps(lead),
            "scores": LeadScore.choices,
            "conversation": lead.customer.conversations.first() if lead.customer_id else None,
        }
        return render(request, "crm/lead_detail.html", context)


def stage_steps(lead: Lead) -> list[dict[str, Any]]:
    """The pipeline as a progress bar: each stage marked done, current or todo.

    A won lead shows every step done; a lost lead keeps the steps it reached and ends in "Lost".
    """
    path = [*OPEN_STAGES, LeadStage.LOST if lead.stage == LeadStage.LOST else LeadStage.WON]
    values = [stage.value for stage in path]
    current = values.index(lead.stage) if lead.stage in values else 0
    return [
        {
            "value": stage.value,
            "label": stage.label,
            "state": "done" if i < current else "current" if i == current else "todo",
        }
        for i, stage in enumerate(path)
    ]


def lead_panels(lead: Lead, user: Any) -> dict[str, Any]:
    """Customer balance and invoices (sales), when available (FR-023)."""
    panels: dict[str, Any] = {}
    if lead.customer_id is None:
        return panels
    try:
        from sales import services as sales
    except ImportError:  # pragma: no cover
        return panels
    if hasattr(sales, "customer_balance") and user.has_perm("sales.view_invoice"):
        panels["balance"] = sales.customer_balance(lead.customer)
        panels["credit"] = sales.customer_credit(lead.customer)
        panels["invoices"] = sales.invoices_for_lead(lead, user)
    return panels


class LeadEditView(ModulePermissionRequiredMixin, View):
    """Edit requirement details and score."""

    permission_required = "crm.change_lead"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Form."""
        lead = scoped_lead(request, pk)
        return render(
            request, "crm/lead_edit.html", {"lead": lead, "form": LeadEditForm(instance=lead)}
        )

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Save."""
        lead = scoped_lead(request, pk)
        form = LeadEditForm(request.POST, instance=lead)
        if form.is_valid():
            form.save()
            messages.success(request, _("Lead saved."))
            return redirect("crm:lead-detail", pk=lead.pk)
        return render(request, "crm/lead_edit.html", {"lead": lead, "form": form})


class LeadMoveFormView(ModulePermissionRequiredMixin, View):
    """POST `Move to stage` without JavaScript (also used for lose and reopen)."""

    permission_required = "crm.change_lead"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Move and go back."""
        lead = scoped_lead(request, pk)
        form = MoveStageForm(request.POST)
        if form.is_valid():
            try:
                services.move_stage(
                    lead,
                    form.cleaned_data["to_stage"],
                    request.user,
                    form.cleaned_data.get("loss_reason"),
                    form.cleaned_data.get("loss_note", ""),
                )
                messages.success(request, _("Stage updated."))
            except DomainError as err:
                messages.error(request, err.message)
        else:
            messages.error(request, _("Choose a stage."))
        return redirect(request.POST.get("next") or lead_detail_url(lead))


class LeadScoreFormView(ModulePermissionRequiredMixin, View):
    """POST Hot / Warm / Cold from the lead panel without JavaScript."""

    permission_required = "crm.change_lead"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Set the score and go back."""
        lead = scoped_lead(request, pk)
        try:
            services.set_score(lead, request.POST.get("score") or None, request.user)
        except DomainError as err:
            messages.error(request, err.message)
        target = request.POST.get("next", "")
        if not url_has_allowed_host_and_scheme(
            target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            target = lead_detail_url(lead)
        return redirect(target)


def lead_detail_url(lead: Lead) -> str:
    """Detail URL."""
    return f"/leads/{lead.pk}/"


class LeadAssignView(ModulePermissionRequiredMixin, View):
    """Manual (re)assign."""

    permission_required = "crm.assign_lead"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Assign and go back."""
        lead = scoped_lead(request, pk)
        form = AssignForm(request.POST)
        if form.is_valid():
            services.assign_lead(lead, request.user, user=form.cleaned_data["user"])
            messages.success(request, _("Lead assigned."))
        return redirect(request.POST.get("next") or lead_detail_url(lead))


class LeadLoseView(LeadMoveFormView):
    """`/leads/<uuid>/lose/` — mark lost with a reason."""

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Force the target stage to LOST."""
        data = request.POST.copy()
        data["to_stage"] = LeadStage.LOST
        request.POST = data  # type: ignore[assignment]
        return super().post(request, pk)


class LeadReopenView(ModulePermissionRequiredMixin, View):
    """`/leads/<uuid>/reopen/` — Sales Manager and above."""

    permission_required = "crm.reopen_lead"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Reopen to the last open stage."""
        lead = scoped_lead(request, pk)
        last_open = (
            lead.stage_changes.filter(from_stage__in=OPEN_STAGES, to_stage=lead.stage)
            .values_list("from_stage", flat=True)
            .first()
            or LeadStage.FOLLOW_UP
        )
        try:
            services.move_stage(lead, last_open, request.user)
            messages.success(request, _("Lead reopened."))
        except DomainError as err:
            messages.error(request, err.message)
        return redirect(lead_detail_url(lead))


class FollowUpListView(ModulePermissionRequiredMixin, ListView):
    """My / team follow-ups, overdue first."""

    permission_required = "crm.view_followup"
    template_name = "crm/followups.html"
    paginate_by = PAGE_SIZE

    def get_queryset(self) -> Any:
        """Pending first, overdue at the top."""
        qs = FollowUp.objects.visible_to(self.request.user).select_related(
            "lead__customer", "customer", "assigned_to"
        )
        if self.request.GET.get("mine"):
            qs = qs.filter(assigned_to=self.request.user)
        status = self.request.GET.get("status", "PENDING")
        if status:
            qs = qs.filter(status=status)
        if self.request.GET.get("overdue"):
            qs = qs.overdue(timezone.now())
        return qs.order_by("due_at")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Now, for the overdue flag."""
        return {
            **super().get_context_data(**kwargs),
            "now": timezone.now(),
            "done_form": FollowUpDoneForm(),
        }


class FollowUpCreateView(ModulePermissionRequiredMixin, View):
    """Schedule a follow-up on a lead (`?lead=`) or customer (`?customer=`)."""

    permission_required = "crm.add_followup"

    def _target(self, request: HttpRequest) -> dict[str, Any]:
        from customers.models import Customer

        lead_id = request.GET.get("lead") or request.POST.get("lead")
        customer_id = request.GET.get("customer") or request.POST.get("customer")
        if lead_id:
            return {"lead": scoped_lead(request, lead_id)}
        if customer_id:
            return {
                "customer": get_object_or_404(
                    Customer.objects.visible_to(request.user), pk=customer_id
                )
            }
        raise Http404

    def get(self, request: HttpRequest) -> HttpResponse:
        """Form."""
        target = self._target(request)
        form = FollowUpForm(
            initial={"assigned_to": request.user.pk, "note": request.GET.get("note", "")}
        )
        return render(request, "crm/followup_form.html", {"form": form, **target})

    def post(self, request: HttpRequest) -> HttpResponse:
        """Create."""
        target = self._target(request)
        form = FollowUpForm(request.POST)
        if form.is_valid():
            follow_up = services.create_follow_up({**form.cleaned_data, **target}, request.user)
            messages.success(request, _("Follow-up scheduled."))
            if follow_up.lead_id:
                return redirect("crm:lead-detail", pk=follow_up.lead_id)
            return redirect("crm:followup-list")
        return render(request, "crm/followup_form.html", {"form": form, **target})


class FollowUpDoneView(ModulePermissionRequiredMixin, View):
    """Mark a follow-up done."""

    permission_required = "crm.change_followup"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Done."""
        follow_up = get_object_or_404(FollowUp.objects.visible_to(request.user), pk=pk)
        form = FollowUpDoneForm(request.POST)
        form.is_valid()
        services.complete_follow_up(follow_up, form.cleaned_data.get("outcome", ""), request.user)
        messages.success(request, _("Follow-up done."))
        return redirect(request.POST.get("next") or "crm:followup-list")


__all__ = ["LoginRequiredMixin"]
