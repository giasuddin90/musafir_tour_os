"""Generic settings screens: one list template and one form template for every settings table."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.contrib import messages
from django.db.models import Model
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.generic import CreateView, ListView, UpdateView

from core.constants import PAGE_SIZE
from core.mixins import ModulePermissionRequiredMixin

STATUS_ATTR = "is_active"


def _cell_kind(attr: str, value: Any) -> str:
    """How a cell is shown: the active flag as a status badge, other flags as yes/no,
    numbers right-aligned in mono, everything else as text."""
    if isinstance(value, bool):
        return "status" if attr == STATUS_ATTR else "bool"
    if isinstance(value, (int, Decimal)):
        return "num"
    return "text"


class SettingsListView(ModulePermissionRequiredMixin, ListView):
    """Paginated list with configurable columns: `columns = [(label, attr), …]`.

    The first text column links to the edit page; `is_active` shows as a status badge. A module
    can give the list an `intro` line, its own `create_label`, `empty_text` and `search_label`,
    and a `rows_template` partial (thead + tbody) for richer rows.
    """

    template_name = "includes/settings_list.html"
    paginate_by = PAGE_SIZE
    columns: list[tuple[Any, str]] = []
    title: Any = ""
    intro: Any = ""
    create_label: Any = ""
    empty_text: Any = ""
    empty_icon = "inbox"
    search_label: Any = ""
    rows_template = ""
    create_url_name = ""
    edit_url_name = ""
    create_perm = ""
    search_fields: tuple[str, ...] = ()

    def get_queryset(self) -> Any:
        """Optionally filtered by `?q=`."""
        qs = super().get_queryset()
        q = self.request.GET.get("q", "").strip()
        if q and self.search_fields:
            from django.db.models import Q

            cond = Q()
            for f in self.search_fields:
                cond |= Q(**{f"{f}__icontains": q})
            qs = qs.filter(cond)
        return qs

    def _row(self, obj: Model) -> dict[str, Any]:
        """One row: typed cells, the index of the cell that links, the edit URL and the object."""
        cells = []
        for label, attr in self.columns:
            value: Any = obj
            for part in attr.split("."):
                value = getattr(value, part, "")
                if callable(value):
                    value = value()
            cells.append({"label": label, "value": value, "kind": _cell_kind(attr, value)})
        link_index = next((i for i, c in enumerate(cells) if c["kind"] == "text"), 0)
        url = reverse(self.edit_url_name, args=[obj.pk]) if self.edit_url_name else ""
        return {"cells": cells, "link_index": link_index, "url": url, "obj": obj}

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Typed rows, headers aligned like their cells, and the list's wording."""
        ctx = super().get_context_data(**kwargs)
        rows = [self._row(obj) for obj in ctx["object_list"]]
        first = rows[0]["cells"] if rows else []
        headers = []
        for i, (label, attr) in enumerate(self.columns):
            kind = first[i]["kind"] if first else ""
            headers.append(
                {"label": _("Status") if attr == STATUS_ATTR else label, "num": kind == "num"}
            )
        can_create = bool(self.create_url_name) and (
            not self.create_perm or self.request.user.has_perm(self.create_perm)
        )
        ctx.update(
            {
                "title": self.title,
                "intro": self.intro,
                "headers": headers,
                "rows": rows,
                "create_url": reverse(self.create_url_name) if can_create else "",
                "create_label": self.create_label or _("Add"),
                "empty_text": self.empty_text,
                "empty_icon": self.empty_icon,
                "search_label": self.search_label,
                "rows_template": self.rows_template,
                "searchable": bool(self.search_fields),
            }
        )
        return ctx


class _SettingsFormMixin(ModulePermissionRequiredMixin):
    """Shared settings form: title, back link, submit label and an optional help panel."""

    template_name = "includes/settings_form.html"
    title: Any = ""
    list_url_name = ""
    submit_label: Any = ""
    fields_template = ""
    help_template = ""

    def get_success_url(self) -> str:
        """Back to the list."""
        return reverse(self.list_url_name)

    def form_valid(self, form: Any) -> Any:
        """Save and say what was saved."""
        response = super().form_valid(form)  # type: ignore[misc]
        obj = self.object  # type: ignore[attr-defined]
        messages.success(
            self.request, _("Saved %(name)s.") % {"name": obj}  # type: ignore[attr-defined]
        )
        return response

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Add the title, back link, submit label and help panel."""
        ctx: dict[str, Any] = super().get_context_data(**kwargs)  # type: ignore[misc]
        ctx["title"] = self.title
        ctx["back_url"] = reverse(self.list_url_name)
        ctx["submit_label"] = self.submit_label
        ctx["fields_template"] = self.fields_template
        if self.help_template:
            ctx["help_template"] = self.help_template
        return ctx


class SettingsCreateView(_SettingsFormMixin, CreateView):
    """Create a settings row."""


class SettingsUpdateView(_SettingsFormMixin, UpdateView):
    """Edit a settings row."""

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Title includes the object; the button says the change is saved."""
        ctx = super().get_context_data(**kwargs)
        obj: Model = self.object
        ctx["title"] = f"{self.title}: {obj}"
        ctx["submit_label"] = self.submit_label or _("Save changes")
        return ctx
