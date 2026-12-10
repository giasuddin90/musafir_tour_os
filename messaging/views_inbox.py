"""Conversations inbox pages (contracts/routes.md Messaging). Every action is a plain form POST."""

from __future__ import annotations

import datetime as dt

from typing import Any

from django.contrib import messages
from django.http import FileResponse, Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View

from core.exceptions import DomainError
from core.mixins import ModulePermissionRequiredMixin
from crm.constants import LeadStage
from customers.constants import DocType
from messaging import services
from messaging.constants import DeliveryStatus
from messaging.forms import NoteForm, ReplyForm, SaveAttachmentForm
from messaging.models import ChannelAccount, Conversation, Interaction, MessageAttachment

FILTER_KEYS = ("q", "channel", "unread", "mine", "unassigned", "stage")


def scoped_conversation(request: HttpRequest, pk: Any) -> Conversation:
    """A conversation the user may see, else 404."""
    return get_object_or_404(
        Conversation.objects.visible_to(request.user).select_related(
            "customer", "channel_account", "branch"
        ),
        pk=pk,
    )


def inbox_filters(params: Any) -> dict[str, Any]:
    """Filters from the query string."""
    return {
        "channel": params.get("channel", ""),
        "unread": params.get("unread") == "1",
        "mine": params.get("mine") == "1",
        "unassigned": params.get("unassigned") == "1",
        "stage": params.get("stage", ""),
        "q": params.get("q", ""),
    }


def inbox_js_strings() -> dict[str, Any]:
    """Translated labels for rows and messages that `inbox.js` builds after a poll."""
    return {
        "statuses": dict(DeliveryStatus.choices),
        "stages": dict(LeadStage.choices),
        "internal_note": _("Internal note"),
        "deleted": _("Deleted by customer"),
        "attachment": _("Attachment"),
        "downloading": _("Downloading…"),
        "edited": _("Edited"),
        "no_lead": _("No lead yet"),
        "unassigned": _("Unassigned"),
        "unread": _("Unread"),
        "today": _("Today"),
        "yesterday": _("Yesterday"),
        "attached": _("Attached:"),
        "send_failed": _("The reply could not be sent. Check your connection and try again."),
        "typing": _("%(name)s is typing"),
        "viewing": _("%(name)s is viewing"),
    }


def inbox_list_context(request: HttpRequest) -> dict[str, Any]:
    """The conversation list pane, shared by the inbox and an open conversation."""
    filters = request.GET.copy()
    for key in list(filters):
        if key not in FILTER_KEYS or not filters.get(key):
            del filters[key]
    tab_base = filters.copy()
    for key in ("channel", "unread", "page"):
        tab_base.pop(key, None)
    unread = services.unread_total(request.user)
    tabs = []
    for label, extra in (
        (_("All"), {}),
        ("WhatsApp", {"channel": "WHATSAPP"}),
        ("Messenger", {"channel": "MESSENGER"}),
        (_("Unread"), {"unread": "1"}),
    ):
        query = tab_base.copy()
        query.update(extra)
        active = all(request.GET.get(k) == v for k, v in extra.items()) and (
            bool(extra) or not (request.GET.get("channel") or request.GET.get("unread"))
        )
        count = unread if extra.get("unread") and unread else None
        tabs.append({"label": label, "query": query.urlencode(), "active": active, "count": count})
    return {
        "tabs": tabs,
        "inbox_strings": inbox_js_strings(),
        "page_obj": services.inbox(
            request.user, inbox_filters(request.GET), request.GET.get("page")
        ),
        "stages": LeadStage.choices,
        "now": timezone.now(),
        "filter_qs": filters.urlencode(),
        "channel_accounts": ChannelAccount.objects.filter(is_active=True).order_by("channel"),
        "more_filters": sum(1 for k in ("mine", "unassigned", "stage") if request.GET.get(k)),
    }


class InboxView(ModulePermissionRequiredMixin, View):
    """`/inbox/` — conversation list with filters and search (FR-019b)."""

    permission_required = "messaging.view_conversation"

    def get(self, request: HttpRequest) -> HttpResponse:
        """List."""
        return render(request, "messaging/inbox.html", inbox_list_context(request))


class ConversationView(ModulePermissionRequiredMixin, View):
    """`/inbox/<uuid>/` — full history beside the lead/customer summary (FR-019c)."""

    permission_required = "messaging.view_conversation"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Open (and mark read)."""
        conversation = scoped_conversation(request, pk)
        before = request.GET.get("before")
        items = services.conversation_messages(
            conversation,
            request.user,
            before_id=int(before) if before and before.isdigit() else None,
        )
        services.mark_read(conversation, request.user)
        last_inbound = services.conversation_last_inbound(conversation)
        window_ends = last_inbound + dt.timedelta(hours=24) if last_inbound else None
        lead = services.conversation_lead(conversation)
        travellers = conversation.customer.travellers.all() if conversation.customer_id else []
        context = {
            **inbox_list_context(request),
            "conversation": conversation,
            "items": items,
            "has_earlier": bool(items)
            and conversation.messages.filter(occurred_at__lt=items[0].occurred_at).exists(),
            "lead": lead,
            "owner": services.conversation_owner(conversation),
            "window_open": services.window_open(last_inbound),
            "window_ends": window_ends,
            "reply_form": ReplyForm(),
            "note_form": NoteForm(prefix="note"),
            "can_reply": request.user.has_perm("messaging.add_interaction"),
            "can_save": request.user.has_perm("customers.add_customerdocument"),
            "doc_types": DocType.choices,
            "travellers": travellers,
            "last_id": items[-1].pk if items else 0,
            "balance": _balance(conversation, request.user),
            "assignable": _assignable(request.user),
        }
        return render(request, "messaging/conversation.html", context)


def _balance(conversation: Conversation, user: Any) -> Any:
    if not conversation.customer_id or not user.has_perm("sales.view_invoice"):
        return None
    try:
        from sales.services import customer_balance
    except ImportError:  # pragma: no cover
        return None
    return customer_balance(conversation.customer)


def _assignable(user: Any) -> Any:
    if not user.has_perm("crm.assign_lead"):
        return []
    from django.contrib.auth import get_user_model

    return (
        get_user_model()
        .objects.filter(is_active=True, role__group__permissions__codename="view_conversation")
        .distinct()
    )


class ReplyView(ModulePermissionRequiredMixin, View):
    """POST `/inbox/<uuid>/reply/` — text, file or template."""

    permission_required = "messaging.add_interaction"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Send and return to the conversation."""
        conversation = scoped_conversation(request, pk)
        form = ReplyForm(request.POST, request.FILES)
        form.is_valid()
        data = form.cleaned_data
        try:
            services.reply_in_conversation(
                conversation,
                request.user,
                text=data.get("text", ""),
                file=data.get("file"),
                template_key=data.get("template_key") or None,
            )
            messages.success(request, _("Reply queued."))
        except DomainError as err:
            messages.error(request, err.message)
        return redirect("messaging:conversation", pk=conversation.pk)


class NoteView(ModulePermissionRequiredMixin, View):
    """POST `/inbox/<uuid>/note/` — internal note, never sent."""

    permission_required = "messaging.add_interaction"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Add the note."""
        conversation = scoped_conversation(request, pk)
        try:
            text = request.POST.get("note-text") or request.POST.get("text", "")
            services.add_note(conversation, request.user, text)
        except DomainError as err:
            messages.error(request, err.message)
        return redirect("messaging:conversation", pk=conversation.pk)


class TakeView(ModulePermissionRequiredMixin, View):
    """POST `/inbox/<uuid>/take/`."""

    permission_required = "messaging.view_unassigned_conversation"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Take it."""
        from crm.services import take_conversation

        conversation = scoped_conversation(request, pk)
        try:
            take_conversation(conversation, request.user)
            messages.success(request, _("The conversation is now yours."))
        except DomainError as err:
            messages.error(request, err.message)
        return redirect("messaging:conversation", pk=conversation.pk)


class AssignView(ModulePermissionRequiredMixin, View):
    """POST `/inbox/<uuid>/assign/` — assign the conversation's lead (manager)."""

    permission_required = "crm.assign_lead"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Assign."""
        from django.contrib.auth import get_user_model

        from crm.services import assign_lead

        conversation = scoped_conversation(request, pk)
        user = get_object_or_404(get_user_model(), pk=request.POST.get("user"), is_active=True)
        lead = services.conversation_lead(conversation)
        if lead is not None:
            assign_lead(lead, request.user, user=user)
        elif conversation.customer_id:
            customer = conversation.customer
            customer.owner = user
            customer.save(update_fields=["owner", "updated_at"])
        messages.success(request, _("Assigned to %(name)s.") % {"name": user})
        return redirect("messaging:inbox")


class RetryView(ModulePermissionRequiredMixin, View):
    """POST `/inbox/<uuid>/messages/<id>/retry/`."""

    permission_required = "messaging.add_interaction"

    def post(self, request: HttpRequest, pk: Any, message_id: int) -> HttpResponse:
        """Retry a failed reply."""
        conversation = scoped_conversation(request, pk)
        interaction = get_object_or_404(Interaction, pk=message_id, conversation=conversation)
        try:
            services.retry_reply(interaction, request.user)
            messages.success(request, _("Retrying."))
        except DomainError as err:
            messages.error(request, err.message)
        return redirect("messaging:conversation", pk=conversation.pk)


class AttachmentView(ModulePermissionRequiredMixin, View):
    """GET `/inbox/<uuid>/attachments/<id>/` — private chat file."""

    permission_required = "messaging.view_conversation"

    def get(self, request: HttpRequest, pk: Any, attachment_id: int) -> FileResponse:
        """Return the file."""
        conversation = scoped_conversation(request, pk)
        attachment = get_object_or_404(
            MessageAttachment, pk=attachment_id, interaction__conversation=conversation
        )
        if not attachment.file:
            raise Http404
        inline = attachment.kind == "IMAGE" or attachment.mime_type == "application/pdf"
        response = FileResponse(
            attachment.file.open("rb"),
            as_attachment=not inline,
            filename=attachment.original_name or "file",
        )
        response["Cache-Control"] = "private, no-store"
        return response


class SaveAttachmentView(ModulePermissionRequiredMixin, View):
    """POST `/inbox/<uuid>/attachments/<id>/save/` — "Save to documents" (FR-019g)."""

    permission_required = "customers.add_customerdocument"

    def post(self, request: HttpRequest, pk: Any, attachment_id: int) -> HttpResponse:
        """Copy into the vault."""
        conversation = scoped_conversation(request, pk)
        attachment = get_object_or_404(
            MessageAttachment, pk=attachment_id, interaction__conversation=conversation
        )
        form = SaveAttachmentForm(request.POST)
        if not form.is_valid():
            messages.error(request, _("Choose a document type."))
            return redirect("messaging:conversation", pk=conversation.pk)
        traveller = None
        if form.cleaned_data.get("traveller") and conversation.customer_id:
            traveller = conversation.customer.travellers.filter(
                pk=form.cleaned_data["traveller"]
            ).first()
        try:
            services.save_attachment_to_vault(
                attachment, form.cleaned_data["doc_type"], traveller, request.user
            )
            messages.success(request, _("Saved to the customer's documents."))
        except DomainError as err:
            messages.error(request, err.message)
        return redirect("messaging:conversation", pk=conversation.pk)
