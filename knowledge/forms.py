"""Knowledge base forms."""

from __future__ import annotations

from typing import Any

from django import forms
from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapModelForm, DateInput
from core.models import Country
from knowledge.models import KnowledgeArticle


class KnowledgeArticleForm(BootstrapModelForm):
    """Create or edit an article."""

    class Meta:
        model = KnowledgeArticle
        fields = [
            "title",
            "kind",
            "service_type",
            "countries",
            "language",
            "status",
            "valid_until",
            "owner",
            "body",
        ]
        widgets = {
            "countries": forms.SelectMultiple(attrs={"size": 8}),
            "valid_until": DateInput(),
            "body": forms.Textarea(attrs={"rows": 12}),
        }
        labels = {"kind": _("Type"), "service_type": _("Service")}
        help_texts = {
            "countries": _(
                "Leave empty for any country. Hold Ctrl (Cmd on a Mac) to pick more than one."
            ),
            "valid_until": _("Leave empty if it does not expire."),
            "status": _("Only published articles are shown to all staff."),
            "owner": _("The person who keeps this article up to date."),
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        pk = self.instance.pk
        # Active countries and staff, plus any inactive one this article already links to.
        linked = Country.objects.filter(knowledge_articles=pk) if pk else Country.objects.none()
        self.fields["countries"].queryset = (  # type: ignore[attr-defined]
            Country.objects.active() | linked
        ).distinct()
        users = get_user_model().objects.filter(is_active=True)
        if self.instance.owner_id:
            users = users | get_user_model().objects.filter(pk=self.instance.owner_id)
        self.fields["owner"].queryset = users.distinct().order_by(  # type: ignore[attr-defined]
            "full_name"
        )
