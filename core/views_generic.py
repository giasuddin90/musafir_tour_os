"""Generic settings screens: one list template and one form template for every settings table."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.db.models import Model
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.generic import CreateView, ListView, UpdateView

from core.constants import PAGE_SIZE
from core.mixins import ModulePermissionRequiredMixin


class SettingsListView(ModulePermissionRequiredMixin, ListView):
    """Paginated list with configurable columns: `columns = [(label, attr), …]`."""

    template_name = "includes/settings_list.html"
    paginate_by = PAGE_SIZE
    columns: list[tuple[Any, str]] = []
    title: Any = ""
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

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Rows as lists of cell values plus the edit link."""
        ctx = super().get_context_data(**kwargs)
        rows = []
        for obj in ctx["object_list"]:
            cells = []
            for _label, attr in self.columns:
                value: Any = obj
                for part in attr.split("."):
                    value = getattr(value, part, "")
                    if callable(value):
                        value = value()
                cells.append(value)
            url = reverse(self.edit_url_name, args=[obj.pk]) if self.edit_url_name else ""
            rows.append({"cells": cells, "url": url, "obj": obj})
        can_create = bool(self.create_url_name) and (
            not self.create_perm or self.request.user.has_perm(self.create_perm)
        )
        ctx.update(
            {
                "title": self.title,
                "headers": [label for label, _a in self.columns],
                "rows": rows,
                "create_url": reverse(self.create_url_name) if can_create else "",
                "searchable": bool(self.search_fields),
            }
        )
        return ctx


class _SettingsFormMixin(ModulePermissionRequiredMixin):
    template_name = "includes/settings_form.html"
    title: Any = ""
    list_url_name = ""
    success_message = _("Saved.")

    def get_success_url(self) -> str:
        """Back to the list."""
        return reverse(self.list_url_name)

    def form_valid(self, form: Any) -> Any:
        """Save and confirm."""
        response = super().form_valid(form)  # type: ignore[misc]
        messages.success(self.request, self.success_message)  # type: ignore[attr-defined]
        return response

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Add the title and back link."""
        ctx: dict[str, Any] = super().get_context_data(**kwargs)  # type: ignore[misc]
        ctx["title"] = self.title
        ctx["back_url"] = reverse(self.list_url_name)
        return ctx


class SettingsCreateView(_SettingsFormMixin, CreateView):
    """Create a settings row."""


class SettingsUpdateView(_SettingsFormMixin, UpdateView):
    """Edit a settings row."""

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Title includes the object."""
        ctx = super().get_context_data(**kwargs)
        obj: Model = self.object
        ctx["title"] = f"{self.title}: {obj}"
        return ctx
