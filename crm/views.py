"""CRM pages (contracts/routes.md CRM): list, board, manual entry, detail, follow-ups."""

from __future__ import annotations

import datetime as dt

from typing import Any

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, Exists, F, OuterRef, Q
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateformat import format as date_format
from django.utils.dateparse import parse_date
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views import View
from django.views.generic import ListView

from core.constants import PAGE_SIZE
from core.exceptions import DomainError
from core.http import redirect_to_next, safe_next_url
from core.mixins import ModulePermissionRequiredMixin
from crm import services
from crm.constants import (
    OPEN_STAGES,
    ChangeReason,
    FollowUpStatus,
    LeadScore,
    LeadService,
    LeadStage,
)
from crm.forms import (
    AssignForm,
    FollowUpDoneForm,
    FollowUpForm,
    LeadNoteForm,
    LeadEditForm,
    ManualLeadForm,
    MoveStageForm,
)
from crm.models import FollowUp, Lead, LeadSource, LeadStageChange, LossReason

# The list's lead panel shows only the newest few entries, so its height stays the same as a
# lead's history grows; the lead page shows the rest.
PANEL_ACTIVITY_LIMIT = 5
# Newest entries on the lead page's Activity and Notes cards.
ACTIVITY_LIMIT = 50
# Lead list date ranges (`arrived_from`/`arrived_to`, `closed_from`/`closed_to`): the field each
# one filters on and its chip text. The CRM report links to them.
LEAD_DATE_RANGES = {
    "arrived": ("created_at", gettext_lazy("Arrived")),
    "closed": ("closed_at", gettext_lazy("Closed")),
}
# Lead list filters with no field in the filter bar (the CRM report links to them). The bar's form
# carries them as hidden inputs, so a search keeps them; their chips remove them.
LEAD_HIDDEN_FILTERS = (
    "arrived_from",
    "arrived_to",
    "closed_from",
    "closed_to",
    "open",
    "no_next",
    "no_reply",
    "added_by",
    "assigned_to",
    "staff",
)


def scoped_lead(request: HttpRequest, pk: Any) -> Lead:
    """A lead inside the user's scope, else 404."""
    return get_object_or_404(Lead.objects.visible_to(request.user), pk=pk)


def date_param(params: Any, name: str) -> dt.date | None:
    """A `yyyy-mm-dd` query value as a date; missing or invalid values are None."""
    try:
        return parse_date(params.get(name) or "")
    except ValueError:
        return None


def filter_dates(qs: Any, params: Any, prefix: str, field: str) -> Any:
    """Narrow `qs` to `field` between `<prefix>_from` and `<prefix>_to` (local dates, inclusive)."""
    start, end = date_param(params, f"{prefix}_from"), date_param(params, f"{prefix}_to")
    if start:
        qs = qs.filter(**{f"{field}__date__gte": start})
    if end:
        qs = qs.filter(**{f"{field}__date__lte": end})
    return qs


def range_label(params: Any, prefix: str, what: str) -> str:
    """Chip text for a date range filter ("Closed 1 Nov – 30 Nov 2026"), or "" when unused."""
    start, end = date_param(params, f"{prefix}_from"), date_param(params, f"{prefix}_to")
    if start and end:
        first = date_format(start, "j M" if start.year == end.year else "j M Y")
        when = f"{first} – {date_format(end, 'j M Y')}"
    elif start:
        when = _("from %(day)s") % {"day": date_format(start, "j M Y")}
    elif end:
        when = _("until %(day)s") % {"day": date_format(end, "j M Y")}
    else:
        return ""
    return _("%(what)s %(when)s") % {"what": what, "when": when}


def chip_links(request: HttpRequest, chips: list[tuple[str, tuple[str, ...]]]) -> list[Any]:
    """(label, query string without that chip's keys) for each filter in use.

    The page number and the picked lead are dropped too, so removing a filter starts again at the
    top of the list.
    """
    links = []
    for label, keys in chips:
        params = request.GET.copy()
        for drop in (*keys, "page", "lead"):
            params.pop(drop, None)
        links.append((label, f"?{params.urlencode()}"))
    return links


def filter_leads(qs: Any, params: Any, user: Any) -> Any:
    """Apply list/board filters: stage, score, source, service, owner, overdue, q, plus
    the ones the CRM report links to (date ranges, open only, no next step, no reply, added by)."""
    for field in ("stage", "score", "source", "service"):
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
    if params.get("open") or params.get("no_next"):
        qs = qs.filter(stage__in=OPEN_STAGES)
    if params.get("no_next"):  # open, with no follow-up booked
        pending = FollowUp.objects.filter(lead=OuterRef("pk"), status=FollowUpStatus.PENDING)
        qs = qs.filter(~Exists(pending))
    if params.get("no_reply"):
        qs = qs.filter(first_response_at__isnull=True)
    added_by = params.get("added_by") or ""
    if added_by.isdigit():  # entered by hand by this person
        created = LeadStageChange.objects.filter(
            lead=OuterRef("pk"), reason=ChangeReason.CREATED, changed_by_id=added_by
        )
        qs = qs.filter(Exists(created))
    assigned_to = params.get("assigned_to") or ""
    if assigned_to.isdigit():  # owned by this person, not added by them
        created = LeadStageChange.objects.filter(
            lead=OuterRef("pk"), reason=ChangeReason.CREATED, changed_by_id=assigned_to
        )
        qs = qs.filter(owner_id=assigned_to).filter(~Exists(created))
    staff = params.get("staff") or ""
    if staff.isdigit():  # owned or added by this person
        created = LeadStageChange.objects.filter(
            lead=OuterRef("pk"), reason=ChangeReason.CREATED, changed_by_id=staff
        )
        qs = qs.filter(Q(owner_id=staff) | Exists(created))
    for prefix, (field, _label) in LEAD_DATE_RANGES.items():
        qs = filter_dates(qs, params, prefix, field)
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
        base = filter_leads(Lead.objects.visible_to(self.request.user), params, self.request.user)
        # Open leads only, unless the list asks for a stage or for closed leads (won, lost).
        if not (params.get("stage") or params.get("closed_from") or params.get("closed_to")):
            base = base.filter(stage__in=OPEN_STAGES)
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

    def active_filters(self) -> list[tuple[str, str]]:
        """(label, link without that filter) for each filter in use, shown as removable chips.

        The score has its own tabs, so it is not repeated as a chip.
        """
        g = self.request.GET
        labels: list[tuple[str, tuple[str, ...]]] = []
        if g.get("q"):
            labels.append((f"“{g['q'].strip()}”", ("q",)))
        labels += lead_chips(g)
        if g.get("stage"):
            labels.append((str(dict(LeadStage.choices).get(g["stage"], g["stage"])), ("stage",)))
        owner = g.get("owner")
        if owner:
            labels.append((owner_label(owner), ("owner",)))
        if g.get("overdue"):
            labels.append((_("Overdue follow-up"), ("overdue",)))
        if g.get("open") and not g.get("no_next"):
            labels.append((_("Open only"), ("open",)))
        if g.get("no_next"):
            labels.append((_("No next step"), ("no_next", "open")))
        if g.get("no_reply"):
            labels.append((_("No reply yet"), ("no_reply",)))
        added_by = g.get("added_by") or ""
        if added_by.isdigit():
            labels.append((_("Added by %(name)s") % {"name": owner_label(added_by)}, ("added_by",)))
        assigned_to = g.get("assigned_to") or ""
        if assigned_to.isdigit():
            labels.append(
                (_("Assigned to %(name)s") % {"name": owner_label(assigned_to)}, ("assigned_to",))
            )
        staff = g.get("staff") or ""
        if staff.isdigit():
            labels.append((_("Leads of %(name)s") % {"name": owner_label(staff)}, ("staff",)))
        for prefix, (_field, what) in LEAD_DATE_RANGES.items():
            text = range_label(g, prefix, str(what))
            if text:
                labels.append((text, (f"{prefix}_from", f"{prefix}_to")))
        return chip_links(self.request, labels)

    def hidden_filters(self) -> list[tuple[str, str]]:
        """Filters the bar has no field for, kept as hidden inputs so a search keeps them."""
        g = self.request.GET
        return [(key, g[key]) for key in LEAD_HIDDEN_FILTERS if g.get(key)]

    def filter_context(self) -> dict[str, Any]:
        """Choices for the filter bar."""
        from django.contrib.auth import get_user_model

        params = self.request.GET.copy()
        for key in ("page", "lead"):
            params.pop(key, None)
        return {
            "score_tabs": self.score_tabs(),
            "summary": lead_summary(self.request.user),
            "active_filters": self.active_filters(),
            "hidden_filters": self.hidden_filters(),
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


def lead_chips(g: Any) -> list[tuple[str, tuple[str, ...]]]:
    """Chips for the lead filters the lead list and follow-ups page share: service, channel."""
    labels: list[tuple[str, tuple[str, ...]]] = []
    if g.get("source"):
        source = LeadSource.objects.filter(code=g["source"]).first()
        labels.append((source.name if source else g["source"], ("source",)))
    if g.get("service"):
        labels.append(
            (str(dict(LeadService.choices).get(g["service"], g["service"])), ("service",))
        )
    return labels


def owner_label(value: str) -> str:
    """Chip text for the owner filter: me, unassigned or the person's name."""
    if value == "me":
        return _("Mine")
    if value == "none":
        return _("Unassigned")
    from django.contrib.auth import get_user_model

    user = get_user_model().objects.filter(pk=value).first() if value.isdigit() else None
    return str(user) if user else value


def lead_summary(user: Any) -> dict[str, int]:
    """Counts for the strip above the leads: open, new today, unassigned, overdue follow-up.

    Calculated on every request from the leads this user may see; never stored.
    """
    now = timezone.now()
    start_of_day = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
    overdue = Q(follow_ups__status=FollowUpStatus.PENDING, follow_ups__due_at__lt=now)
    counts = (
        Lead.objects.visible_to(user)
        .filter(stage__in=OPEN_STAGES)
        .aggregate(
            open=Count("pk", distinct=True),
            new_today=Count("pk", filter=Q(created_at__gte=start_of_day), distinct=True),
            unassigned=Count("pk", filter=Q(owner__isnull=True), distinct=True),
            overdue=Count("pk", filter=overdue, distinct=True),
        )
    )
    return {key: int(value or 0) for key, value in counts.items()}


class LeadListView(ModulePermissionRequiredMixin, LeadFilterContext, ListView):
    """List view with filters and search."""

    permission_required = "crm.view_lead"
    template_name = "crm/lead_list.html"
    paginate_by = PAGE_SIZE

    def get_queryset(self) -> Any:
        """Scoped and filtered leads."""
        qs = Lead.objects.visible_to(self.request.user).select_related(
            "customer", "owner", "source"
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
            # One extra row tells the panel whether to link to the rest on the lead page.
            activity = lead_activity(selected, limit=PANEL_ACTIVITY_LIMIT + 1)
            context.update(
                selected=selected,
                selected_activity=activity[:PANEL_ACTIVITY_LIMIT],
                selected_activity_more=len(activity) > PANEL_ACTIVITY_LIMIT,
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
    """Newest messages, notes, stage changes and follow-ups for the lead panel, newest first.

    One mixed list on purpose: the panel is a quick look. The lead page splits notes from
    activity.
    """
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
    # Owner-only changes keep the stage; they are not activity, so skip them before the limit.
    changes = lead.stage_changes.exclude(from_stage=F("to_stage")).order_by("-created_at")
    for change in changes[:limit]:
        text = (
            _("Lead created")
            if not change.from_stage
            else _("Moved to %(stage)s") % {"stage": change.get_to_stage_display()}
        )
        rows.append({"at": change.created_at, "text": text, "channel": "", "inbound": False})
    newest = lead.follow_ups.order_by("-created_at")[:limit]
    for event in follow_up_events(list(newest)):
        rows.append(
            {
                "at": event["at"],
                "text": follow_up_event_text(event["follow_up"], event["closed"]),
                "channel": event["follow_up"].get_channel_display(),
                "inbound": False,
            }
        )
    return sorted(rows, key=lambda row: row["at"], reverse=True)[:limit]


def follow_up_event_text(follow_up: FollowUp, closed: bool) -> str:
    """One line for the lead panel: scheduled for when, or done / cancelled (with the outcome)."""
    if not closed:
        when = date_format(timezone.localtime(follow_up.due_at), "j M, H:i")
        return _("Follow-up scheduled for %(when)s") % {"when": when}
    done = follow_up.status == FollowUpStatus.DONE
    if follow_up.outcome:
        text = _("Follow-up done: %(outcome)s") if done else _("Follow-up cancelled: %(outcome)s")
        return text % {"outcome": follow_up.outcome}
    return _("Follow-up done") if done else _("Follow-up cancelled")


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
        now = timezone.now()
        recent = now - dt.timedelta(days=30)
        overdue = FollowUp.objects.filter(
            lead=OuterRef("pk"), status=FollowUpStatus.PENDING, due_at__lt=now
        )
        qs = (
            qs.filter(Q(stage__in=OPEN_STAGES) | Q(closed_at__gte=recent))
            .annotate(has_overdue_follow_up=Exists(overdue))
            .order_by("-created_at")[:500]
        )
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
        from messaging import services as messaging
        from messaging.constants import LOGGED_CHANNELS
        from messaging.models import Interaction

        timeline = (
            Interaction.objects.filter(
                Q(lead=lead) | Q(customer=lead.customer, conversation__isnull=False)
                if lead.customer_id
                else Q(lead=lead)
            )
            # Calls, meetings and notes written on the lead are in the Notes card instead.
            .exclude(conversation__isnull=True, channel__in=LOGGED_CHANNELS)
            .select_related("author")
            .prefetch_related("attachments")
            .order_by("-occurred_at", "-id")[:50]
        )
        follow_ups = follow_ups_for(lead)
        context: dict[str, Any] = {
            "lead": lead,
            "timeline": timeline,
            "activity": activity_log(lead, follow_ups),
            "notes": messaging.logged_on_lead(lead, limit=ACTIVITY_LIMIT),
            "note_form": LeadNoteForm(),
            "follow_ups": follow_ups,
            "next_stage": next_stage(lead),
            "loss_reasons": LossReason.objects.filter(is_active=True),
            "assign_form": AssignForm(initial={"user": lead.owner_id}),
            "follow_up_form": FollowUpForm(initial={"assigned_to": request.user.pk}),
            "now": timezone.now(),
            "panels": lead_panels(lead, request.user),
            "stage_steps": stage_steps(lead),
            "scores": LeadScore.choices,
            "conversation": lead.customer.conversations.first() if lead.customer_id else None,
        }
        return render(request, "crm/lead_detail.html", context)


def activity_log(lead: Lead, follow_ups: list[FollowUp] | None = None) -> list[dict[str, Any]]:
    """What the system recorded on the lead: stage and owner changes and follow-ups.

    Newest first. Each row has `at` and either `change` (a LeadStageChange) or `follow_up` (see
    `follow_up_events`). Calls, meetings and notes staff write are on the Notes card instead, so
    the two never mix. Pass the lead's follow-ups when the page has them already, to save a query.
    """
    changes = lead.stage_changes.select_related("changed_by", "previous_owner", "new_owner")
    rows: list[dict[str, Any]] = [
        {"at": c.created_at, "change": c} for c in changes[:ACTIVITY_LIMIT]
    ]
    rows += follow_up_events(follow_ups_for(lead) if follow_ups is None else follow_ups)
    return sorted(rows, key=lambda row: row["at"], reverse=True)[:ACTIVITY_LIMIT]


def follow_up_events(follow_ups: list[FollowUp]) -> list[dict[str, Any]]:
    """Each follow-up as activity: when it was scheduled and, once closed, when it was closed.

    Read from the follow-ups themselves (created and completed time and person), so nothing is
    stored twice. A row has `at`, `follow_up` and `closed` (its `status` says done or cancelled).
    """
    rows: list[dict[str, Any]] = []
    for follow_up in follow_ups:
        rows.append({"at": follow_up.created_at, "follow_up": follow_up, "closed": False})
        if follow_up.status != FollowUpStatus.PENDING and follow_up.completed_at:
            rows.append({"at": follow_up.completed_at, "follow_up": follow_up, "closed": True})
    return rows


class LeadNoteView(ModulePermissionRequiredMixin, View):
    """Write a call, meeting or note on a lead's Notes card."""

    permission_required = ("crm.view_lead", "messaging.add_interaction")

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Save the entry, then show it on the lead page's Notes card."""
        lead = scoped_lead(request, pk)
        form = LeadNoteForm(request.POST)
        if not form.is_valid():
            messages.error(request, str(next(iter(form.errors.values()))[0]))
        else:
            try:
                services.log_activity(
                    lead, form.cleaned_data["kind"], form.cleaned_data["text"], request.user
                )
            except DomainError as err:
                messages.error(request, err.message)
            else:
                messages.success(request, _("Note saved."))
        return redirect(reverse("crm:lead-detail", args=[lead.pk]) + "#notes")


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


def next_stage(lead: Lead) -> LeadStage | None:
    """The stage after the current one in the pipeline; None once the lead is closed."""
    if lead.stage not in OPEN_STAGES:
        return None
    index = OPEN_STAGES.index(LeadStage(lead.stage))
    return OPEN_STAGES[index + 1] if index + 1 < len(OPEN_STAGES) else LeadStage.WON


def follow_ups_for(lead: Lead) -> list[FollowUp]:
    """Pending follow-ups first (soonest due on top), then the rest, newest first."""
    rows = list(lead.follow_ups.select_related("assigned_to", "created_by", "completed_by"))
    pending = sorted(
        (f for f in rows if f.status == FollowUpStatus.PENDING), key=lambda f: f.due_at
    )
    others = sorted(
        (f for f in rows if f.status != FollowUpStatus.PENDING),
        key=lambda f: f.due_at,
        reverse=True,
    )
    return [*pending, *others]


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
        return redirect_to_next(request, lead_detail_url(lead))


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
        return redirect_to_next(request, lead_detail_url(lead))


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
        return redirect_to_next(request, lead_detail_url(lead))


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


def followup_bucket(due_at: dt.datetime, now: dt.datetime) -> str:
    """Which day group a pending follow-up falls in, by local (Dhaka) calendar day."""
    if due_at < now:
        return "overdue"
    days = (timezone.localtime(due_at).date() - timezone.localtime(now).date()).days
    if days == 0:
        return "today"
    if days == 1:
        return "tomorrow"
    return "week" if days < 7 else "later"


BUCKET_LABELS = {
    "overdue": gettext_lazy("Overdue"),
    "today": gettext_lazy("Today"),
    "tomorrow": gettext_lazy("Tomorrow"),
    "week": gettext_lazy("This week"),
    "later": gettext_lazy("Later"),
}


def followup_summary(qs: Any, now: dt.datetime) -> dict[str, int]:
    """Counts for the summary tiles: overdue, rest of today, the next 7 days, done today."""
    start = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow = start + dt.timedelta(days=1)
    pending = Q(status=FollowUpStatus.PENDING)
    counts = qs.aggregate(
        overdue=Count("pk", filter=pending & Q(due_at__lt=now)),
        today=Count("pk", filter=pending & Q(due_at__gte=now, due_at__lt=tomorrow)),
        week=Count(
            "pk", filter=pending & Q(due_at__gte=tomorrow, due_at__lt=start + dt.timedelta(days=7))
        ),
        done_today=Count("pk", filter=Q(status=FollowUpStatus.DONE, completed_at__gte=start)),
    )
    return {key: int(value or 0) for key, value in counts.items()}


class FollowUpListView(ModulePermissionRequiredMixin, ListView):
    """My / team follow-ups grouped by day, overdue first."""

    permission_required = "crm.view_followup"
    template_name = "crm/followups.html"
    paginate_by = PAGE_SIZE

    def base_queryset(self) -> Any:
        """Follow-ups the user may see, narrowed to their own with `?mine=1`."""
        qs = FollowUp.objects.visible_to(self.request.user)
        if self.request.GET.get("mine"):
            qs = qs.filter(assigned_to=self.request.user)
        return qs

    def get_queryset(self) -> Any:
        """Pending by due time; done by when it was done, latest first."""
        qs = self.base_queryset().select_related("lead__customer", "customer", "assigned_to")
        status = self.request.GET.get("status", FollowUpStatus.PENDING)
        if status:
            qs = qs.filter(status=status)
        if self.request.GET.get("overdue"):
            qs = qs.overdue(timezone.now())
        qs = self.narrow(qs, self.request.GET)
        if status == FollowUpStatus.DONE:
            return qs.order_by("-completed_at", "-due_at")
        return qs.order_by("due_at")

    @staticmethod
    def narrow(qs: Any, g: Any) -> Any:
        """Filters the CRM report links to: assignee, due and done dates, lead follow-ups only
        and the lead's service and channel."""
        assigned = g.get("assigned") or ""
        if assigned.isdigit():
            qs = qs.filter(assigned_to_id=assigned)
        qs = filter_dates(qs, g, "due", "due_at")
        qs = filter_dates(qs, g, "done", "completed_at")
        if g.get("about") == "lead":
            qs = qs.filter(lead__isnull=False)
        for field in ("service", "source"):
            if g.get(field):
                qs = qs.filter(**{f"lead__{field}": g[field]})
        return qs

    def active_filters(self) -> list[Any]:
        """(label, link without it) for each filter in use, shown as removable chips."""
        g = self.request.GET
        labels: list[tuple[str, tuple[str, ...]]] = []
        assigned = g.get("assigned") or ""
        if assigned.isdigit():
            labels.append((owner_label(assigned), ("assigned",)))
        if g.get("overdue"):
            labels.append((_("Overdue only"), ("overdue",)))
        text = range_label(g, "due", _("Due"))
        if text:
            labels.append((text, ("due_from", "due_to")))
        text = range_label(g, "done", _("Done"))
        if text:
            labels.append((text, ("done_from", "done_to")))
        if g.get("about") == "lead":
            labels.append((_("Lead follow-ups"), ("about",)))
        labels += lead_chips(g)
        return chip_links(self.request, labels)

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Day groups for the page, summary counts and the tab state."""
        context = super().get_context_data(**kwargs)
        now = timezone.now()
        status = self.request.GET.get("status", FollowUpStatus.PENDING)
        groups: list[tuple[str, str, list[FollowUp]]] = []
        if status == FollowUpStatus.PENDING:
            for follow_up in context["page_obj"]:
                key = followup_bucket(follow_up.due_at, now)
                if not groups or groups[-1][0] != key:
                    groups.append((key, str(BUCKET_LABELS[key]), []))
                groups[-1][2].append(follow_up)
        return {
            **context,
            "now": now,
            "status": status,
            "groups": groups,
            "summary": followup_summary(self.base_queryset(), now),
            "active_filters": self.active_filters(),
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
    close = staticmethod(services.complete_follow_up)
    success_message = gettext_lazy("Follow-up done.")

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Close it with the outcome, then go back to where the button was."""
        follow_up = get_object_or_404(FollowUp.objects.visible_to(request.user), pk=pk)
        form = FollowUpDoneForm(request.POST)
        form.is_valid()
        try:
            self.close(follow_up, form.cleaned_data.get("outcome", ""), request.user)
        except DomainError as err:
            messages.error(request, err.message)
        else:
            messages.success(request, self.success_message)
        return redirect_to_next(request, "crm:followup-list")


class FollowUpCancelView(FollowUpDoneView):
    """Cancel a follow-up that is no longer needed (same form: the note is the reason)."""

    close = staticmethod(services.cancel_follow_up)
    success_message = gettext_lazy("Follow-up cancelled.")


class FollowUpEditView(ModulePermissionRequiredMixin, View):
    """Change a pending follow-up (customers often move the call), then go back via `next`."""

    permission_required = "crm.change_followup"

    def _follow_up(self, request: HttpRequest, pk: int) -> FollowUp:
        return get_object_or_404(
            FollowUp.objects.visible_to(request.user).select_related("lead", "customer"), pk=pk
        )

    def _render(self, request: HttpRequest, follow_up: FollowUp, form: Any) -> HttpResponse:
        return render(
            request,
            "crm/followup_form.html",
            {
                "form": form,
                "follow_up": follow_up,
                "lead": follow_up.lead,
                "customer": follow_up.customer,
                "next": safe_next_url(request) or "",
            },
        )

    def _back(self, request: HttpRequest, follow_up: FollowUp) -> HttpResponse:
        if follow_up.lead_id:
            return redirect_to_next(request, "crm:lead-detail", pk=follow_up.lead_id)
        return redirect_to_next(request, "crm:followup-list")

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Form at the follow-up's current values; a closed one goes back with a message."""
        follow_up = self._follow_up(request, pk)
        if follow_up.status != FollowUpStatus.PENDING:
            messages.error(request, _("This follow-up is already closed."))
            return self._back(request, follow_up)
        return self._render(request, follow_up, FollowUpForm(instance=follow_up))

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Save the new time, channel, note or assignee."""
        follow_up = self._follow_up(request, pk)
        form = FollowUpForm(request.POST, instance=follow_up)
        if not form.is_valid():
            return self._render(request, follow_up, form)
        try:
            follow_up = services.reschedule_follow_up(follow_up, form.cleaned_data, request.user)
        except DomainError as err:
            messages.error(request, err.message)
        else:
            when = date_format(timezone.localtime(follow_up.due_at), "j M Y, H:i")
            messages.success(request, _("Follow-up moved to %(when)s.") % {"when": when})
        return self._back(request, follow_up)


__all__ = ["LoginRequiredMixin"]
