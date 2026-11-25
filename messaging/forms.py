"""Messaging forms: reply, note, channel accounts, timeline entries."""

from __future__ import annotations

from typing import Any

from django import forms
from django.utils.translation import gettext_lazy as _

from company.models import MessageTemplate
from core.forms import BootstrapForm, BootstrapModelForm
from customers.constants import DocType
from messaging.models import ChannelAccount


class ReplyForm(BootstrapForm):
    """Text, file or approved template (FR-019c)."""

    text = forms.CharField(
        label=_("Reply"), required=False, widget=forms.Textarea(attrs={"rows": 3})
    )
    file = forms.FileField(label=_("Attach a file (PDF, JPEG, PNG; up to 16 MB)"), required=False)
    template_key = forms.ChoiceField(label=_("Or send an approved template"), required=False)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        templates = MessageTemplate.objects.filter(channel="WHATSAPP", is_active=True).exclude(
            whatsapp_template_name=""
        )
        self.fields["template_key"].choices = [("", "—")] + [  # type: ignore[attr-defined]
            (t.key, t.get_key_display()) for t in templates
        ]


class NoteForm(BootstrapForm):
    """Internal note."""

    text = forms.CharField(label=_("Internal note"), widget=forms.Textarea(attrs={"rows": 2}))


class SaveAttachmentForm(BootstrapForm):
    """'Save to documents'."""

    doc_type = forms.ChoiceField(label=_("Document type"), choices=DocType.choices)
    traveller = forms.IntegerField(required=False)


class ChannelAccountForm(BootstrapModelForm):
    """Channel account: only the env prefix is stored, never secrets."""

    class Meta:
        model = ChannelAccount
        fields = ["channel", "display_name", "external_id", "branch", "env_prefix", "is_active"]

    def clean_env_prefix(self) -> str:
        """Upper-case env prefix."""
        value = str(self.cleaned_data["env_prefix"]).strip().upper()
        if not value.replace("_", "").isalnum():
            raise forms.ValidationError(_("Letters, digits and underscores only."))
        return value


class TimelineEntryForm(BootstrapForm):
    """Reply on the original channel, or log a call or note (customer timeline)."""

    KIND_CHOICES = [
        ("REPLY", _("Reply on WhatsApp/Messenger")),
        ("CALL", _("Log a call")),
        ("NOTE", _("Add a note")),
    ]
    kind = forms.ChoiceField(label=_("Type"), choices=KIND_CHOICES)
    channel = forms.ChoiceField(
        label=_("Channel"),
        required=False,
        choices=[("WHATSAPP", "WhatsApp"), ("MESSENGER", "Messenger")],
    )
    text = forms.CharField(label=_("Text"), widget=forms.Textarea(attrs={"rows": 2}))
