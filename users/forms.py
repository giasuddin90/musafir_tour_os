"""User forms: sign-in, own profile, password, staff and roles."""

from __future__ import annotations

from typing import Any

from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.models import Permission
from django.utils.functional import lazy
from django.utils.text import capfirst
from django.utils.translation import gettext_lazy as _

from company.models import Branch
from core.constants import DataLevel, Module
from core.forms import BootstrapForm, BootstrapModelForm
from users.models import Role, User

APP_LABELS = {
    "crm": _("CRM"),
    "customers": _("Customers"),
    "messaging": _("Messaging"),
    "sales": _("Sales"),
    "vendors": _("Vendors"),
    "finance": _("Accounts"),
    "company": _("Company settings"),
    "users": _("Users"),
    "audit": _("Audit"),
}

# Layout of the role screen: areas → modules → the apps whose permissions sit under each module's
# data level. Every Module appears once; Operations has a data level but no actions here yet.
ROLE_AREAS: list[tuple[Any, list[str]]] = [
    (_("Sales and customers"), [Module.CRM, Module.CUSTOMERS, Module.SALES]),
    (_("Money"), [Module.VENDORS, Module.FINANCE]),
    (_("Operations"), [Module.OPERATIONS]),
    (_("Administration"), [Module.SETTINGS, Module.USERS, Module.AUDIT]),
]
MODULE_APPS: dict[str, list[str]] = {
    Module.CRM: ["crm", "messaging"],
    Module.CUSTOMERS: ["customers"],
    Module.SALES: ["sales"],
    Module.VENDORS: ["vendors"],
    Module.FINANCE: ["finance"],
    Module.SETTINGS: ["company"],
    Module.USERS: ["users"],
    Module.AUDIT: ["audit"],
    Module.OPERATIONS: [],
}
LEVEL_HINTS = {
    DataLevel.OWN: _("only their own records"),
    DataLevel.TEAM: _("their records and those of people who report to them"),
    DataLevel.BRANCH: _("every record in their branch"),
    DataLevel.COMPANY: _("every record in every branch"),
}
# Columns of the permission matrix, in display order (Django's default model permissions).
PERM_ACTIONS: list[tuple[str, Any]] = [
    ("view", _("View")),
    ("add", _("Add")),
    ("change", _("Change")),
    ("delete", _("Delete")),
]


class SignInForm(BootstrapForm):
    """Email + password (no second factor, FR-004)."""

    email = forms.EmailField(
        label=_("Email"),
        widget=forms.EmailInput(
            attrs={"autocomplete": "username", "placeholder": _("Enter your email")}
        ),
    )
    password = forms.CharField(
        label=_("Password"),
        widget=forms.PasswordInput(
            attrs={"autocomplete": "current-password", "placeholder": _("Enter your password")}
        ),
    )


class MeForm(BootstrapModelForm):
    """Own name and mobile."""

    class Meta:
        model = User
        fields = ["full_name", "mobile"]


class NewPasswordMixin(forms.Form):
    """Two matching new passwords that pass Django's validators."""

    new_password1 = forms.CharField(
        label=_("New password"),
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text=lazy(
            lambda: " ".join(password_validation.password_validators_help_texts()), str
        )(),
    )
    new_password2 = forms.CharField(
        label=_("Repeat new password"),
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    user: Any = None

    def clean(self) -> dict[str, Any]:
        """Passwords must match and be strong enough."""
        data = super().clean() or {}
        p1, p2 = data.get("new_password1"), data.get("new_password2")
        if p1 and p2 and p1 != p2:
            self.add_error("new_password2", _("The two passwords do not match."))
        elif p1:
            try:
                password_validation.validate_password(p1, self.user)
            except forms.ValidationError as err:
                self.add_error("new_password1", err)
        return data


class OwnPasswordForm(BootstrapForm, NewPasswordMixin):
    """Change own password; the current one is required."""

    current_password = forms.CharField(
        label=_("Current password"),
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    field_order = ["current_password", "new_password1", "new_password2"]

    def __init__(self, *args: Any, user: Any = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.user = user


class ResetPasswordForm(BootstrapForm, NewPasswordMixin):
    """Super admin sets a new password for a user."""

    def __init__(self, *args: Any, user: Any = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.user = user


class StaffUserForm(BootstrapModelForm):
    """Create or edit a staff member with role, branch and reporting line."""

    branch = forms.ModelChoiceField(
        queryset=Branch.objects.filter(is_active=True), label=_("Branch")
    )
    reports_to = forms.ModelChoiceField(
        queryset=User.objects.filter(is_active=True),
        required=False,
        label=_("Reports to"),
        help_text=_("A manager whose role has Team data level sees this person’s records."),
    )
    designation = forms.CharField(
        required=False, label=_("Designation"), help_text=_("Job title, e.g. Senior consultant.")
    )
    password = forms.CharField(
        required=False,
        label=_("Initial password"),
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text=_("Only for new users. Give it to the user in person."),
    )

    class Meta:
        model = User
        fields = ["email", "full_name", "mobile", "role", "is_active"]
        labels = {"email": _("Email"), "is_active": _("Active")}
        help_texts = {
            "email": _("They sign in with this address."),
            "is_active": _("Inactive staff can’t sign in. Their past records keep their name."),
        }
        widgets = {
            "mobile": forms.TextInput(
                attrs={"type": "tel", "inputmode": "tel", "autocomplete": "off"}
            ),
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["role"].required = True
        if self.instance.pk:
            self.fields.pop("password")
            profile = getattr(self.instance, "staff_profile", None)
            if profile:
                self.initial.update(
                    {
                        "branch": profile.branch_id,
                        "reports_to": profile.reports_to_id,
                        "designation": profile.designation,
                    }
                )
            self.fields["reports_to"].queryset = User.objects.filter(is_active=True).exclude(  # type: ignore[attr-defined]  # noqa: E501
                pk=self.instance.pk
            )
        else:
            self.fields["password"].required = True

    def clean_email(self) -> str:
        """Lower-case emails."""
        return str(self.cleaned_data["email"]).strip().lower()

    def clean_password(self) -> str:
        """Validate the initial password."""
        password = self.cleaned_data.get("password", "")
        if password:
            password_validation.validate_password(password)
        return str(password)

    def clean(self) -> dict[str, Any]:
        """Block deactivation while the user owns open work (spec edge case)."""
        from users.services import can_deactivate

        data = super().clean() or {}
        if self.instance.pk and self.instance.is_active and not data.get("is_active"):
            reasons = can_deactivate(self.instance)
            if reasons:
                raise forms.ValidationError(
                    _("Reassign this user's work before deactivating: %(r)s.")
                    % {"r": ", ".join(reasons)}
                )
        return data


class RoleForm(BootstrapModelForm):
    """Role: Module → Action permissions grid, data level per module, discount limit."""

    class Meta:
        model = Role
        fields = ["name", "discount_limit_percent"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        current = (
            set(self.instance.group.permissions.values_list("pk", flat=True))
            if self.instance.pk
            else set()
        )
        levels = (
            dict(self.instance.module_scopes.values_list("module", "data_level"))
            if self.instance.pk
            else {}
        )
        self.perm_fields: list[tuple[str, Any]] = []
        # pk → (app, record type, action or None for a special permission, label); layout only.
        self._perm_meta: dict[str, tuple[str, str, str | None, str]] = {}
        for app, label in APP_LABELS.items():
            perms = (
                Permission.objects.filter(content_type__app_label=app)
                .select_related("content_type")
                .order_by("content_type__model", "codename")
            )
            if not perms:
                continue
            for p in perms:
                model = p.content_type.model
                action = p.codename.split("_", 1)[0]
                std = p.codename == f"{action}_{model}" and action in dict(PERM_ACTIONS)
                perm_label = str(p.name).removeprefix("Can ")
                self._perm_meta[str(p.pk)] = (
                    app,
                    str(capfirst(p.content_type.name)),
                    action if std else None,
                    str(capfirst(perm_label)),
                )
            name = f"perms_{app}"
            self.fields[name] = forms.MultipleChoiceField(
                label=label,
                required=False,
                choices=[(p.pk, p.name) for p in perms],
                widget=forms.CheckboxSelectMultiple,
                initial=[p.pk for p in perms if p.pk in current],
            )
            self.perm_fields.append((name, label))
        self.level_fields = []
        for module, module_label in Module.choices:
            name = f"level_{module}"
            # Radios, not a select: the role screen shows the four levels side by side.
            self.fields[name] = forms.ChoiceField(
                label=module_label,
                choices=DataLevel.choices,
                initial=levels.get(module, DataLevel.OWN),
                widget=forms.RadioSelect,
            )
            self.level_fields.append(name)

    def permission_sections(self) -> list[dict[str, Any]]:
        """Group the level radios and permission checkboxes for the role screen's matrix.

        Areas hold modules; a module holds its data-level field and one group of rows per app;
        a row is one record type with a cell per PERM_ACTIONS column (widget None when the record
        has no such permission), then its
        special permissions. Only regroups the existing bound fields: the POST is unchanged.
        """
        app_rows: dict[str, dict[str, dict[str, Any]]] = {}
        columns = [a for a, _l in PERM_ACTIONS]
        for name, _label in self.perm_fields:
            for widget in self[name]:
                app, record, action, label = self._perm_meta[str(widget.data["value"])]
                row = app_rows.setdefault(app, {}).setdefault(
                    record,
                    {
                        "name": record,
                        "cells": [{"label": lbl, "widget": None} for _a, lbl in PERM_ACTIONS],
                        "special": [],
                    },
                )
                if action is None:
                    row["special"].append({"widget": widget, "label": label})
                else:
                    row["cells"][columns.index(action)]["widget"] = widget
        labels = dict(self.perm_fields)
        areas = []
        for area_label, modules in ROLE_AREAS:
            items = []
            for module in modules:
                groups = [
                    {"label": labels[f"perms_{app}"], "rows": list(app_rows[app].values())}
                    for app in MODULE_APPS[module]
                    if app in app_rows
                ]
                items.append(
                    {
                        "key": module,
                        "label": Module(module).label,
                        "level": self[f"level_{module}"],
                        "groups": groups,
                    }
                )
            areas.append({"label": area_label, "modules": items})
        return areas

    def level_hints(self) -> list[tuple[Any, Any]]:
        """(level label, what it means) for the legend above the matrix."""
        return [(label, LEVEL_HINTS[DataLevel(value)]) for value, label in DataLevel.choices]

    def perm_actions(self) -> list[Any]:
        """Column headings of the permission matrix."""
        return [label for _a, label in PERM_ACTIONS]

    def selected_permission_ids(self) -> list[int]:
        """Every ticked permission."""
        ids: list[int] = []
        for name, _label in self.perm_fields:
            ids += [int(v) for v in self.cleaned_data.get(name, [])]
        return ids

    def levels(self) -> dict[str, str]:
        """Data level per module."""
        return {name.removeprefix("level_"): self.cleaned_data[name] for name in self.level_fields}
