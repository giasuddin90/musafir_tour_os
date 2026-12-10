"""Staff and role settings screens (contracts/routes.md Settings)."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.contrib.auth.models import Group
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views import View

from core.exceptions import DomainError
from core.mixins import ModulePermissionRequiredMixin
from core.views_generic import SettingsCreateView, SettingsListView, SettingsUpdateView
from users import services
from users.forms import ResetPasswordForm, RoleForm, StaffUserForm
from users.models import Role, RoleModuleScope, StaffProfile, User


class UserListView(SettingsListView):
    """Staff list."""

    model = User
    permission_required = "users.view_user"
    rows_template = "users/settings/_staff_rows.html"
    title = gettext_lazy("Staff")
    intro = gettext_lazy(
        "Everyone who signs in. The role decides which modules they see and how much data."
    )
    create_label = gettext_lazy("Add staff member")
    empty_text = gettext_lazy("No staff yet. Add the people who will sign in.")
    empty_icon = "people"
    search_label = gettext_lazy("Name or email")
    columns = [
        (gettext_lazy("Name"), "full_name"),
        (gettext_lazy("Email"), "email"),
        (gettext_lazy("Role"), "role"),
        (gettext_lazy("Branch"), "branch"),
        (gettext_lazy("Active"), "is_active"),
    ]
    create_url_name = "users:user-new"
    create_perm = "users.add_user"
    edit_url_name = "users:user-edit"
    search_fields = ("full_name", "email")

    def get_queryset(self) -> Any:
        """With role and branch."""
        return super().get_queryset().select_related("role", "staff_profile__branch")


class _StaffSave:
    def form_valid(self, form: StaffUserForm) -> Any:
        """Save the user and their staff profile together."""
        with transaction.atomic():
            user = form.save(commit=False)
            if form.cleaned_data.get("password"):
                user.set_password(form.cleaned_data["password"])
            user.save()
            StaffProfile.objects.update_or_create(
                user=user,
                defaults={
                    "branch": form.cleaned_data["branch"],
                    "reports_to": form.cleaned_data.get("reports_to"),
                    "designation": form.cleaned_data.get("designation", ""),
                },
            )
        self.object = user
        messages.success(self.request, _("Staff member saved."))  # type: ignore[attr-defined]
        return redirect("users:user-list")


class UserCreateView(_StaffSave, SettingsCreateView):
    """Add a staff member."""

    model = User
    form_class = StaffUserForm
    permission_required = "users.add_user"
    fields_template = "users/settings/_staff_fields.html"
    help_template = "users/settings/_staff_help.html"
    title = gettext_lazy("New staff member")
    submit_label = gettext_lazy("Add staff member")
    list_url_name = "users:user-list"


class UserUpdateView(_StaffSave, SettingsUpdateView):
    """Edit or deactivate a staff member."""

    model = User
    form_class = StaffUserForm
    permission_required = "users.change_user"
    fields_template = "users/settings/_staff_fields.html"
    help_template = "users/settings/_staff_help.html"
    title = gettext_lazy("Staff member")
    list_url_name = "users:user-list"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Show the reset-password link to the super admin."""
        ctx = super().get_context_data(**kwargs)
        if self.request.user.is_superuser:
            ctx["extra_links"] = [
                (_("Reset password"), reverse("users:reset-password", args=[self.object.pk]))
            ]
        return ctx


class ResetPasswordView(ModulePermissionRequiredMixin, View):
    """Super admin sets a new password; the user's other sessions end."""

    permission_required = "users.reset_password"

    def has_permission(self) -> bool:
        """Super admin only."""
        return bool(self.request.user.is_superuser and super().has_permission())

    def _render(self, request: HttpRequest, form: ResetPasswordForm, target: User) -> HttpResponse:
        return render(
            request, "users/settings/reset_password.html", {"form": form, "target": target}
        )

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Show the form."""
        target = get_object_or_404(User, pk=pk)
        return self._render(request, ResetPasswordForm(user=target), target)

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Set the new password."""
        target = get_object_or_404(User, pk=pk)
        form = ResetPasswordForm(request.POST, user=target)
        if form.is_valid():
            try:
                services.reset_password(target, form.cleaned_data["new_password1"], request.user)
            except DomainError as err:
                raise Http404 from err
            messages.success(
                request,
                _("Password reset. Give the new password to %(name)s in person.")
                % {"name": target},
            )
            return redirect("users:user-edit", pk=target.pk)
        return self._render(request, form, target)


class RoleListView(SettingsListView):
    """Roles."""

    model = Role
    permission_required = "users.change_role"
    rows_template = "users/settings/_role_rows.html"
    title = gettext_lazy("Roles")
    intro = gettext_lazy(
        "A role decides which modules staff open, what they can do there and how much data "
        "they see."
    )
    create_label = gettext_lazy("Add role")
    empty_text = gettext_lazy("No roles yet. Add one for each kind of job, such as sales.")
    empty_icon = "shield-lock"
    columns = [
        (gettext_lazy("Name"), "name"),
        (gettext_lazy("Discount limit %"), "discount_limit_percent"),
        (gettext_lazy("System role"), "is_system"),
    ]
    create_url_name = "users:role-new"
    create_perm = "users.add_role"
    edit_url_name = "users:role-edit"

    def get_queryset(self) -> Any:
        """With the number of active staff in each role."""
        return (
            super()
            .get_queryset()
            .annotate(active_staff=Count("users", filter=Q(users__is_active=True)))
            # Meta.ordering is dropped from GROUP BY queries, so order again.
            .order_by("name")
        )


class _RoleSave:
    template_name = "users/settings/role_form.html"

    def form_valid(self, form: RoleForm) -> Any:
        """Save the role, its group permissions and module data levels."""
        with transaction.atomic():
            role = form.save(commit=False)
            if not role.pk:
                role.group = Group.objects.create(name=f"role:{role.name}")
            role.save()
            role.group.permissions.set(form.selected_permission_ids())
            for module, level in form.levels().items():
                RoleModuleScope.objects.update_or_create(
                    role=role, module=module, defaults={"data_level": level}
                )
        self.object = role
        messages.success(self.request, _("Role saved."))  # type: ignore[attr-defined]
        return redirect("users:role-list")


class RoleCreateView(_RoleSave, SettingsCreateView):
    """Add a role."""

    model = Role
    form_class = RoleForm
    permission_required = "users.add_role"
    title = gettext_lazy("New role")
    list_url_name = "users:role-list"


class RoleUpdateView(_RoleSave, SettingsUpdateView):
    """Edit a role."""

    model = Role
    form_class = RoleForm
    permission_required = "users.change_role"
    title = gettext_lazy("Role")
    list_url_name = "users:role-list"
