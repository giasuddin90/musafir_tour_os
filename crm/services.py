"""CRM services (contracts/services.md crm.services, research R10–R12, R25)."""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy

from company.services import default_branch, get_settings
from core.constants import NotificationKind
from core.exceptions import DomainError
from core.models import Notification
from core.services import notify, notify_many
from crm.constants import (
    AUTO_SOURCES,
    CLOSED_STAGES,
    OPEN_STAGES,
    AssignmentStrategy,
    ChangeReason,
    FollowUpStatus,
    DEFAULT_MANUAL_SOURCE,
    LeadService,
    LeadStage,
    SourceKind,
)
from crm.models import AssignmentRule, FollowUp, Lead, LeadSource, LeadStageChange

WEEKDAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

# --------------------------------------------------------------------------- helpers


def lead_url(lead: Lead) -> str:
    """Detail URL of a lead."""
    return f"/leads/{lead.pk}/"


def _log_change(
    lead: Lead,
    from_stage: str,
    to_stage: str,
    by_user: Any,
    reason: str = "",
    previous_owner: Any = None,
    new_owner: Any = None,
) -> LeadStageChange:
    return LeadStageChange.objects.create(
        lead=lead,
        from_stage=from_stage,
        to_stage=to_stage,
        changed_by=by_user if getattr(by_user, "pk", None) else None,
        reason=reason,
        previous_owner=previous_owner,
        new_owner=new_owner,
    )


def pickup_users(branch: Any = None) -> list[Any]:
    """Users who may take unassigned leads/conversations (FR-019e)."""
    from users.services import active_users_with_perm

    return active_users_with_perm("messaging.view_unassigned_conversation", branch)


def working_minutes_between(
    start: dt.datetime, end: dt.datetime, hours: dict[str, list[str]] | None
) -> float:
    """Minutes between start and end that fall inside the branch's working hours (24/7 when none)."""
    if end <= start:
        return 0.0
    if not hours:
        return (end - start).total_seconds() / 60
    tz = timezone.get_current_timezone()
    start_l, end_l = start.astimezone(tz), end.astimezone(tz)
    total = 0.0
    day = start_l.date()
    while day <= end_l.date():
        span = hours.get(WEEKDAY_KEYS[day.weekday()])
        if span:
            open_h, open_m = (int(x) for x in span[0].split(":"))
            close_h, close_m = (int(x) for x in span[1].split(":"))
            day_open = dt.datetime(day.year, day.month, day.day, open_h, open_m, tzinfo=tz)
            day_close = dt.datetime(day.year, day.month, day.day, close_h, close_m, tzinfo=tz)
            lo, hi = max(day_open, start_l), min(day_close, end_l)
            if hi > lo:
                total += (hi - lo).total_seconds() / 60
        day += dt.timedelta(days=1)
    return total


# --------------------------------------------------------------------------- assignment


def matching_rule(lead: Lead) -> AssignmentRule | None:
    """The active rule with the lowest priority number that matches the lead's service and branch."""
    for rule in AssignmentRule.objects.filter(is_active=True).order_by("priority", "id"):
        if rule.service and rule.service != lead.service:
            continue
        if rule.branch_id and rule.branch_id != lead.branch_id:
            continue
        return rule
    return None


def _eligible(rule: AssignmentRule) -> list[Any]:
    return list(rule.pool.filter(is_active=True).order_by("id"))


def _pick_from_rule(rule: AssignmentRule, exclude_id: int | None = None) -> Any:
    """Owner chosen by the rule. Round-robin advances its pointer under a row lock; when
    reassigning (`exclude_id`), the next user after the current owner is chosen."""
    if rule.strategy == AssignmentStrategy.MANUAL:
        return None
    pool = _eligible(rule)
    if not pool:
        return None
    if rule.strategy == AssignmentStrategy.FIXED_USER:
        others = [u for u in pool if u.pk != exclude_id]
        return (others or pool)[0]
    locked = AssignmentRule.objects.select_for_update(of=("self",)).get(pk=rule.pk)
    ids = [u.pk for u in pool]
    if exclude_id in ids:
        index = (ids.index(exclude_id) + 1) % len(pool)
    else:
        index = locked.last_assigned_index % len(pool)
    locked.last_assigned_index = index + 1
    locked.save(update_fields=["last_assigned_index", "updated_at"])
    return pool[index]


def _set_owner(lead: Lead, owner: Any, by_user: Any, reason: str) -> Lead:
    previous = lead.owner
    lead.owner = owner
    lead.assigned_at = timezone.now() if owner is not None else None
    lead.save(update_fields=["owner", "assigned_at", "updated_at"])
    _log_change(lead, lead.stage, lead.stage, by_user, reason, previous, owner)
    if lead.customer is not None and owner is not None and lead.customer.owner_id is None:
        from customers.services import touch_customer_owner

        touch_customer_owner(lead.customer, owner)
    return lead


@transaction.atomic
def assign_lead(lead: Lead, by_user: Any = None, user: Any = None) -> Lead:
    """Assign manually (`user`) or by the matching rule; unassigned auto leads notify pick-up users."""
    lead = Lead.objects.select_for_update(of=("self",)).get(pk=lead.pk)
    if user is not None:
        if lead.owner_id == user.pk:
            return lead
        previous = lead.owner
        reason = ChangeReason.REASSIGNED if previous else ChangeReason.ASSIGNED
        _set_owner(lead, user, by_user, reason)
        notify(
            user, NotificationKind.LEAD_ASSIGNED, f"Lead assigned to you: {lead}", lead_url(lead)
        )
        if previous is not None and previous != user:
            notify(
                previous,
                NotificationKind.LEAD_REASSIGNED,
                f"Lead moved to {user}: {lead}",
                lead_url(lead),
            )
        return lead
    rule = matching_rule(lead)
    owner = _pick_from_rule(rule) if rule else None
    if owner is None and lead.source_id not in AUTO_SOURCES:
        owner = by_user
    if owner is not None:
        _set_owner(lead, owner, by_user, ChangeReason.ASSIGNED)
        if owner != by_user:
            notify(
                owner,
                NotificationKind.LEAD_ASSIGNED,
                f"New lead assigned to you: {lead}",
                lead_url(lead),
            )
    else:
        notify_many(
            pickup_users(lead.branch),
            NotificationKind.UNASSIGNED_LEAD,
            f"Unassigned {lead.source} lead: {lead}",
            lead_url(lead),
            dedupe_key=f"unassigned-lead:{lead.pk}",
        )
    return lead


def reassign_unanswered_leads(now: dt.datetime | None = None) -> int:
    """Reassign NEW leads whose owner did not respond in time (working minutes only, FR-021)."""
    now = now or timezone.now()
    default_minutes = get_settings().lead_response_minutes
    count = 0
    candidates = Lead.objects.filter(
        stage=LeadStage.NEW,
        owner__isnull=False,
        first_response_at__isnull=True,
        assigned_at__isnull=False,
    ).select_related("branch", "owner")
    for lead in candidates:
        rule = matching_rule(lead)
        if rule is None or rule.strategy == AssignmentStrategy.MANUAL:
            continue
        limit = rule.response_minutes or default_minutes
        assert lead.assigned_at is not None
        if working_minutes_between(lead.assigned_at, now, lead.branch.working_hours) < limit:
            continue
        with transaction.atomic():
            locked = Lead.objects.select_for_update(of=("self",)).get(pk=lead.pk)
            if locked.first_response_at or locked.stage != LeadStage.NEW:
                continue
            new_owner = _pick_from_rule(rule, exclude_id=locked.owner_id)
            if new_owner is None or new_owner.pk == locked.owner_id:
                continue
            previous = locked.owner
            _set_owner(locked, new_owner, None, ChangeReason.REASSIGNED)
            text = f"Lead reassigned (no response in {limit} min): {locked}"
            notify(new_owner, NotificationKind.LEAD_REASSIGNED, text, lead_url(locked))
            notify(previous, NotificationKind.LEAD_REASSIGNED, text, lead_url(locked))
            count += 1
    return count


# --------------------------------------------------------------------------- lead lifecycle


@transaction.atomic
def create_manual_lead(data: dict[str, Any], by_user: Any) -> Lead:
    """Quick manual entry for phone, walk-in and other sources; links or creates the customer (FR-018)."""
    from customers.services import ContactInfo, get_or_create_from_contact

    source = data.get("source") or LeadSource.objects.get(code=DEFAULT_MANUAL_SOURCE)
    if source.kind != SourceKind.MANUAL:
        raise DomainError(
            "INVALID_SOURCE", "WhatsApp and Messenger leads are created automatically."
        )
    owner = data.get("owner") or by_user
    branch = (
        data.get("branch") or getattr(owner, "branch", None) or by_user.branch or default_branch()
    )
    if branch is None:
        raise DomainError("NO_BRANCH", "Add a branch in company settings before adding leads.")
    customer = data.get("customer")
    if customer is None:
        contact = ContactInfo(
            name=data.get("contact_name", ""),
            phone=data.get("contact_phone", ""),
            email=data.get("contact_email", ""),
            passport=data.get("passport", ""),
        )
        customer, _created = get_or_create_from_contact(contact, owner, branch)
    service = data["service"]
    existing = Lead.objects.open().filter(customer=customer, service=service).first()
    if existing is not None:
        raise DomainError(
            "OPEN_LEAD_EXISTS",
            f"{customer} already has an open {existing.get_service_display()} lead.",
            409,
        )
    lead = Lead.objects.create(
        customer=customer,
        contact_name=data.get("contact_name", "") or customer.name,
        contact_phone=data.get("contact_phone", ""),
        contact_email=data.get("contact_email", ""),
        source=source,
        referral_by=data.get("referral_by", ""),
        campaign_tag=data.get("campaign_tag") or None,
        service=service,
        destination=data.get("destination", ""),
        travel_date=data.get("travel_date"),
        travellers_count=data.get("travellers_count"),
        budget=data.get("budget"),
        score=data.get("score", "") or "",
        owner=owner,
        branch=branch,
        assigned_at=timezone.now(),
    )
    _log_change(lead, "", LeadStage.NEW, by_user, ChangeReason.CREATED, None, owner)
    if data.get("auto_assign"):
        assign_lead(lead, by_user)
    elif owner != by_user:
        notify(
            owner,
            NotificationKind.LEAD_ASSIGNED,
            f"New lead assigned to you: {lead}",
            lead_url(lead),
        )
    return lead


@transaction.atomic
def move_stage(
    lead: Lead, to_stage: str, by_user: Any, loss_reason: Any = None, note: str = ""
) -> Lead:
    """Move a lead between stages (research R11). LOST needs a reason; reopening needs `reopen_lead`."""
    lead = Lead.objects.select_for_update(of=("self",)).get(pk=lead.pk)
    if to_stage not in LeadStage.values:
        raise DomainError("INVALID_TRANSITION", "Unknown stage.", 409)
    if to_stage == lead.stage:
        return lead
    from_stage = lead.stage
    reopening = from_stage in CLOSED_STAGES and to_stage in OPEN_STAGES
    if from_stage in CLOSED_STAGES and to_stage in CLOSED_STAGES:
        raise DomainError("INVALID_TRANSITION", "Reopen the lead before closing it again.", 409)
    if reopening and by_user is not None and not by_user.has_perm("crm.reopen_lead"):
        raise DomainError("REOPEN_NOT_ALLOWED", "Only a sales manager can reopen a lead.", 403)
    if to_stage == LeadStage.LOST and loss_reason is None:
        raise DomainError("LOSS_REASON_REQUIRED", "Select a loss reason.")
    lead.stage = to_stage
    if to_stage in CLOSED_STAGES:
        lead.closed_at = timezone.now()
    if to_stage == LeadStage.LOST:
        lead.loss_reason = loss_reason
        lead.loss_note = note
    if reopening:
        lead.closed_at = None
        lead.loss_reason = None
    if from_stage == LeadStage.NEW and lead.first_response_at is None:
        lead.first_response_at = timezone.now()
    try:
        with transaction.atomic():
            lead.save()
    except IntegrityError as exc:
        raise DomainError(
            "OPEN_LEAD_EXISTS", "This customer already has an open lead for this service.", 409
        ) from exc
    _log_change(
        lead, from_stage, to_stage, by_user, ChangeReason.REOPENED if reopening else note[:60]
    )
    return lead


def set_score(lead: Lead, score: str | None, by_user: Any) -> Lead:
    """Set or clear the manual HOT/WARM/COLD score (FR-020)."""
    from crm.constants import LeadScore

    if score and score not in LeadScore.values:
        raise DomainError("INVALID_SCORE", "Choose HOT, WARM or COLD.")
    lead.score = score or ""
    lead.save(update_fields=["score", "score_source", "updated_at"])
    return lead


def on_invoice_confirmed(lead_id: Any) -> None:
    """Confirming an invoice moves its lead to WON (FR-039a)."""
    lead = Lead.objects.filter(pk=lead_id).first()
    if lead is None or lead.stage == LeadStage.WON:
        return
    with transaction.atomic():
        locked = Lead.objects.select_for_update(of=("self",)).get(pk=lead.pk)
        from_stage = locked.stage
        locked.stage = LeadStage.WON
        locked.closed_at = timezone.now()
        locked.loss_reason = None
        locked.save()
        _log_change(locked, from_stage, LeadStage.WON, None, ChangeReason.AUTO_INVOICE_CONFIRMED)


def mark_first_response(lead: Lead | None) -> None:
    """Record the first outbound response on a lead (research R10)."""
    if lead is not None and lead.first_response_at is None:
        Lead.all_objects.filter(pk=lead.pk, first_response_at__isnull=True).update(
            first_response_at=timezone.now()
        )
        lead.first_response_at = timezone.now()


def log_activity(lead: Lead, kind: str, text: str, by_user: Any) -> Any:
    """Write a call, meeting or note on a lead's activity (prototype lead log).

    It is saved as a timeline row of the lead and of its customer, so the customer page shows it
    too. A call or meeting is contact with the customer, so it counts as the lead's first response
    and stops the no-response reassignment; a note does not.
    """
    from messaging import services as messaging
    from messaging.constants import LOGGED_CHANNELS, Direction, InteractionChannel

    if kind not in LOGGED_CHANNELS:
        raise DomainError("INVALID_ACTIVITY", "Choose note, call or meeting.")
    text = (text or "").strip()
    if not text:
        raise DomainError("EMPTY_NOTE", "Write what happened, then save.")
    direction = Direction.OUTBOUND if kind == InteractionChannel.CALL else Direction.INTERNAL
    entry = messaging.log_interaction(
        lead.customer, kind, text, by_user, direction=direction, lead=lead
    )
    if kind != InteractionChannel.NOTE:
        mark_first_response(lead)
    return entry


# --------------------------------------------------------------------------- follow-ups


def create_follow_up(data: dict[str, Any], by_user: Any) -> FollowUp:
    """Schedule a follow-up on a lead or customer."""
    lead = data.get("lead")
    customer = data.get("customer") or (lead.customer if lead else None)
    if lead is None and customer is None:
        raise DomainError("TARGET_REQUIRED", "Choose a lead or a customer.")
    return FollowUp.objects.create(
        lead=lead,
        customer=customer,
        assigned_to=data.get("assigned_to") or by_user,
        due_at=data["due_at"],
        channel=data.get("channel") or "CALL",
        note=data.get("note", ""),
        created_by=by_user,
    )


def reschedule_follow_up(follow_up: FollowUp, data: dict[str, Any], by_user: Any) -> FollowUp:
    """Change a pending follow-up's time, channel, note or assignee.

    A new time clears `reminded_at`, so the assignee is reminded again before the new time.
    No assignee in `data` keeps the current one. The audit trail records what changed.
    """
    with transaction.atomic():
        locked = FollowUp.objects.select_for_update().get(pk=follow_up.pk)
        if locked.status != FollowUpStatus.PENDING:
            raise DomainError("FOLLOW_UP_CLOSED", "This follow-up is already closed.")
        if data["due_at"] != locked.due_at:
            locked.due_at = data["due_at"]
            locked.reminded_at = None
        locked.channel = data.get("channel") or locked.channel
        if "note" in data:
            locked.note = data["note"]
        locked.assigned_to = data.get("assigned_to") or locked.assigned_to
        locked.save()
    return locked


def complete_follow_up(follow_up: FollowUp, outcome: str, by_user: Any) -> FollowUp:
    """Mark a follow-up done, with what came of it."""
    return _close_follow_up(follow_up, FollowUpStatus.DONE, outcome, by_user)


def cancel_follow_up(follow_up: FollowUp, outcome: str, by_user: Any) -> FollowUp:
    """Cancel a follow-up that is no longer needed; `outcome` says why."""
    return _close_follow_up(follow_up, FollowUpStatus.CANCELLED, outcome, by_user)


def _close_follow_up(follow_up: FollowUp, status: str, outcome: str, by_user: Any) -> FollowUp:
    """Close a pending follow-up once; the row lock stops two people closing it together."""
    with transaction.atomic():
        locked = FollowUp.objects.select_for_update().get(pk=follow_up.pk)
        if locked.status != FollowUpStatus.PENDING:
            raise DomainError("FOLLOW_UP_CLOSED", "This follow-up is already closed.")
        locked.status = status
        locked.completed_at = timezone.now()
        locked.completed_by = by_user
        locked.outcome = (outcome or "").strip()
        locked.save()
    return locked


def send_follow_up_reminders(now: dt.datetime | None = None) -> int:
    """Remind assignees shortly before a follow-up is due (FR-022)."""
    now = now or timezone.now()
    window = dt.timedelta(minutes=get_settings().follow_up_reminder_minutes)
    due = FollowUp.objects.filter(
        status=FollowUpStatus.PENDING,
        reminded_at__isnull=True,
        due_at__gt=now,
        due_at__lte=now + window,
    ).select_related("assigned_to", "lead", "customer")
    count = 0
    for follow_up in due:
        target = follow_up.lead or follow_up.customer
        notify(
            follow_up.assigned_to,
            NotificationKind.FOLLOW_UP_DUE,
            f"Follow-up at {timezone.localtime(follow_up.due_at):%H:%M}: {target}",
            "/follow-ups/",
            dedupe_key=f"followup-due:{follow_up.pk}",
        )
        FollowUp.objects.filter(pk=follow_up.pk).update(reminded_at=now)
        count += 1
    return count


def notify_overdue_follow_ups(now: dt.datetime | None = None) -> int:
    """Alert once per overdue follow-up (overdue is derived, never stored)."""
    now = now or timezone.now()
    count = 0
    for follow_up in FollowUp.objects.overdue(now).select_related(
        "assigned_to", "lead", "customer"
    ):
        key = f"followup-overdue:{follow_up.pk}"
        if Notification.objects.filter(dedupe_key=key).exists():
            continue
        target = follow_up.lead or follow_up.customer
        if notify(
            follow_up.assigned_to,
            NotificationKind.FOLLOW_UP_OVERDUE,
            f"Overdue follow-up: {target}",
            "/follow-ups/",
            key,
        ):
            count += 1
    return count


# --------------------------------------------------------------------------- inbound messages

SERVICE_KEYWORDS = [
    (LeadService.HAJJ_UMRAH, r"\b(umrah|umra|hajj|haj)\b"),
    (LeadService.VISA, r"\bvisa\b"),
    (LeadService.HOTEL, r"\bhotel"),
    (LeadService.MEDICAL, r"\b(medical|hospital|treatment|doctor)\b"),
    (LeadService.STUDY, r"\b(study|university|admission|student)\b"),
    (LeadService.TOUR, r"\b(tour|package|holiday|trip)\b"),
    (LeadService.AIR_TICKET, r"\b(ticket|flight|air|fare)\b"),
]


def infer_service(text: str) -> str:
    """Guess the service from the first message; staff can change it later."""
    lowered = (text or "").lower()
    for service, pattern in SERVICE_KEYWORDS:
        if re.search(pattern, lowered):
            return str(service)
    return str(LeadService.AIR_TICKET)


@transaction.atomic
def ingest_inbound_message(msg: Any) -> Lead | None:
    """Store an inbound WhatsApp/Messenger message, linking customer, conversation and lead (webhooks.md)."""
    from customers.constants import ConsentChannel, ConsentSource, ConsentStatus
    from customers.services import ContactInfo, get_or_create_from_contact, record_consent
    from messaging.constants import STOP_KEYWORDS
    from messaging.models import ChannelAccount
    from messaging.services import (
        append_inbound_message,
        get_or_create_conversation,
        notify_new_message,
    )

    account = ChannelAccount.objects.select_related("branch").get(pk=msg.channel_account_id)
    conversation = get_or_create_conversation(account, msg.sender_id, msg.sender_name)
    customer = conversation.customer
    while customer is not None and customer.merged_into_id:
        customer = customer.merged_into
    if customer is None or customer.is_deleted:
        branch = account.branch or default_branch()
        contact = ContactInfo(
            name=msg.sender_name,
            phone=msg.sender_phone or "",
            whatsapp_id=msg.sender_id if account.channel == "WHATSAPP" else "",
            psid=msg.sender_id if account.channel == "MESSENGER" else "",
        )
        customer, _created = get_or_create_from_contact(contact, None, branch)
    if conversation.customer_id != customer.pk:
        conversation.customer = customer
        conversation.save(update_fields=["customer", "updated_at"])

    text = (msg.text or "").strip()
    if text.upper() in STOP_KEYWORDS:
        if account.channel == "WHATSAPP":
            record_consent(
                customer,
                ConsentChannel.WHATSAPP,
                ConsentStatus.WITHDRAWN,
                ConsentSource.STOP_KEYWORD,
            )
        append_inbound_message(conversation, msg, lead=None)
        return None

    lead = Lead.objects.open().filter(customer=customer).order_by("-created_at").first()
    created = False
    if lead is None:
        lead = Lead.objects.create(
            customer=customer,
            contact_name=msg.sender_name or customer.name,
            contact_phone=msg.sender_phone or "",
            source_id=(
                SourceKind.WHATSAPP if account.channel == "WHATSAPP" else SourceKind.MESSENGER
            ),
            service=infer_service(text),
            branch=customer.branch,
        )
        _log_change(lead, "", LeadStage.NEW, None, ChangeReason.CREATED)
        created = True
    interaction = append_inbound_message(conversation, msg, lead=lead)
    if created:
        assign_lead(lead)
    if interaction is not None:
        notify_new_message(conversation)
    return lead


@transaction.atomic
def take_conversation(conversation: Any, user: Any) -> Lead | None:
    """Assign an unassigned conversation's open lead (and customer) to `user` (row-locked)."""
    if not user.has_perm("messaging.view_unassigned_conversation"):
        raise DomainError("FORBIDDEN", "You cannot take unassigned conversations.", 403)
    customer = conversation.customer
    lead = (
        Lead.objects.select_for_update(of=("self",))
        .open()
        .filter(customer=customer)
        .order_by("-created_at")
        .first()
        if customer
        else None
    )
    if lead is not None:
        if lead.owner_id and lead.owner_id != user.pk:
            raise DomainError("ALREADY_ASSIGNED", f"Already taken by {lead.owner}.", 409)
        if lead.owner_id != user.pk:
            _set_owner(lead, user, user, ChangeReason.TAKEN)
        Notification.objects.filter(dedupe_key=f"unassigned-lead:{lead.pk}", is_read=False).update(
            is_read=True
        )
    elif customer is not None:
        from customers.models import Customer

        locked = Customer.objects.select_for_update(of=("self",)).get(pk=customer.pk)
        if locked.owner_id and locked.owner_id != user.pk:
            raise DomainError("ALREADY_ASSIGNED", f"Already taken by {locked.owner}.", 409)
        locked.owner = user
        locked.save(update_fields=["owner", "updated_at"])
    return lead


def dashboard_counts(user: Any, today: dt.date) -> list[dict[str, Any]]:
    """Cards for the home page."""
    now = timezone.now()
    leads = Lead.objects.visible_to(user).open()
    follow_ups = FollowUp.objects.visible_to(user).filter(status=FollowUpStatus.PENDING)
    leads_url = reverse("crm:lead-list")
    follow_ups_url = reverse("crm:followup-list")
    return [
        {
            "key": "open_leads",
            "label": gettext_lazy("Open leads"),
            "value": leads.count(),
            "url": leads_url,
        },
        {
            "key": "new_leads",
            "label": gettext_lazy("New leads"),
            "value": leads.filter(stage=LeadStage.NEW).count(),
            "url": f"{leads_url}?stage={LeadStage.NEW}",
        },
        {
            "key": "follow_ups_today",
            "label": gettext_lazy("Follow-ups today"),
            "value": follow_ups.filter(due_at__date=today).count(),
            "url": follow_ups_url,
        },
        {
            "key": "overdue_follow_ups",
            "label": gettext_lazy("Overdue follow-ups"),
            "value": follow_ups.filter(due_at__lt=now).count(),
            "url": f"{follow_ups_url}?overdue=1",
        },
    ]
