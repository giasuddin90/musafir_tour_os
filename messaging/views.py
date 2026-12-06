"""Customer timeline entry: reply on the original channel, or log a call / note (FR-019)."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils.translation import gettext as _
from django.views import View

from core.exceptions import DomainError
from core.mixins import ModulePermissionRequiredMixin
from customers.models import Customer
from messaging import services
from messaging.constants import Direction, InteractionChannel
from messaging.forms import TimelineEntryForm


class TimelineEntryView(ModulePermissionRequiredMixin, View):
    """POST `/customers/<uuid>/messages/`."""

    permission_required = "messaging.add_interaction"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Reply through `reply_in_conversation()` (so it also shows in the inbox), or log."""
        customer = get_object_or_404(Customer.objects.visible_to(request.user), pk=pk)
        form = TimelineEntryForm(request.POST)
        if not form.is_valid():
            messages.error(request, _("Type a message."))
            return redirect("customers:detail", pk=customer.pk)
        kind = form.cleaned_data["kind"]
        text = form.cleaned_data["text"]
        try:
            if kind == "REPLY":
                services.reply(
                    customer, form.cleaned_data.get("channel") or "WHATSAPP", text, request.user
                )
                messages.success(request, _("Reply queued."))
            else:
                services.log_interaction(
                    customer,
                    InteractionChannel.CALL if kind == "CALL" else InteractionChannel.NOTE,
                    text,
                    request.user,
                    direction=Direction.OUTBOUND if kind == "CALL" else Direction.INTERNAL,
                )
                messages.success(request, _("Saved to the timeline."))
        except DomainError as err:
            messages.error(request, err.message)
        return redirect(f"/customers/{customer.pk}/?tab=timeline")
