"""Form helpers: Bootstrap classes on every widget, accessible help text."""

from __future__ import annotations

from typing import Any

from django import forms
from django.utils.translation import gettext_lazy as _

from core.models import Country


class BootstrapFormMixin:
    """Add Bootstrap classes and `aria-describedby` to every field's widget."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[call-arg]
        for name, field in self.fields.items():  # type: ignore[attr-defined]
            widget = field.widget
            css = widget.attrs.get("class", "")
            if isinstance(widget, (forms.CheckboxInput,)):
                base = "form-check-input"
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                base = "form-select"
            elif isinstance(widget, (forms.CheckboxSelectMultiple, forms.RadioSelect)):
                base = ""
            else:
                base = "form-control"
            if base and base not in css:
                widget.attrs["class"] = f"{css} {base}".strip()
            if field.help_text:
                help_id = f"id_{self.add_prefix(name)}_help"  # type: ignore[attr-defined]
                widget.attrs.setdefault("aria-describedby", help_id)


class BootstrapForm(BootstrapFormMixin, forms.Form):
    """A plain form with Bootstrap widgets."""


class BootstrapModelForm(BootstrapFormMixin, forms.ModelForm):
    """A model form with Bootstrap widgets."""


class DateInput(forms.DateInput):
    """HTML date picker."""

    input_type = "date"

    def __init__(self, attrs: dict[str, Any] | None = None) -> None:
        super().__init__(attrs=attrs, format="%Y-%m-%d")


class DateTimeInput(forms.DateTimeInput):
    """HTML date-time picker."""

    input_type = "datetime-local"

    def __init__(self, attrs: dict[str, Any] | None = None) -> None:
        super().__init__(attrs=attrs, format="%Y-%m-%dT%H:%M")


class CountryForm(BootstrapModelForm):
    """A country: name and optional ISO code."""

    class Meta:
        model = Country
        fields = ["name", "code", "is_active"]
        labels = {"code": _("ISO code"), "is_active": _("Active")}
        help_texts = {
            "code": _("Two letters, e.g. DE. Leave empty if there is none."),
            "is_active": _("Inactive countries can’t be picked for new records. Old ones keep it."),
        }

    def clean_code(self) -> str | None:
        """Upper-case; empty means no code (stored as null so several rows may lack one)."""
        code = (self.cleaned_data.get("code") or "").strip().upper()
        if not code:
            return None
        if len(code) != 2 or not code.isalpha():
            raise forms.ValidationError(_("Enter two letters, e.g. DE."))
        return code
