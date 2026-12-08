"""User forms: sign-in, own profile, password, staff and roles."""

from __future__ import annotations

from typing import Any

from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.models import Permission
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
        label=_("New password"), widget=forms.PasswordInput(attrs={"autocomplete": "new-password"})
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
        queryset=User.objects.filter(is_active=True), required=False, label=_("Reports to")
    )
    designation = forms.CharField(required=False, label=_("Designation"))
    password = forms.CharField(
        required=False,
        label=_("Initial password"),
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text=_("Only for new users. Give it to the user in person."),
    )

    class Meta:
        model = User
        fields = ["email", "full_name", "mobile", "role", "is_active"]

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
        for app, label in APP_LABELS.items():
            perms = (
                Permission.objects.filter(content_type__app_label=app)
                .select_related("content_type")
                .order_by("content_type__model", "codename")
            )
            if not perms:
                continue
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
            self.fields[name] = forms.ChoiceField(
                label=module_label,
                choices=DataLevel.choices,
                initial=levels.get(module, DataLevel.OWN),
            )
            self.fields[name].widget.attrs["class"] = "form-select"
            self.level_fields.append(name)

    def selected_permission_ids(self) -> list[int]:
        """Every ticked permission."""
        ids: list[int] = []
        for name, _label in self.perm_fields:
            ids += [int(v) for v in self.cleaned_data.get(name, [])]
        return ids

    def levels(self) -> dict[str, str]:
        """Data level per module."""
        return {name.removeprefix("level_"): self.cleaned_data[name] for name in self.level_fields}
