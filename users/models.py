"""Custom user, roles with module scopes, and staff profiles (data-model.md users)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import Group, PermissionsMixin
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from audit.mixins import AuditedModel
from core.constants import DataLevel, Module
from core.models import TimeStampedModel


class UserManager(BaseUserManager["User"]):
    """Users sign in with their email address."""

    use_in_migrations = True

    def create_user(self, email: str, password: str | None = None, **extra: Any) -> User:
        """Create a staff user with a normalised email."""
        if not email:
            raise ValueError("Email is required.")
        user = self.model(email=self.normalize_email(email).lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str | None = None, **extra: Any) -> User:
        """Create the super admin (the only user who can reset passwords)."""
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self.create_user(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin, TimeStampedModel, AuditedModel):
    """A staff member. Permissions come from the role's group (research R3)."""

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150)
    mobile = models.CharField(max_length=20, blank=True)
    role = models.ForeignKey(
        "users.Role", null=True, blank=True, on_delete=models.PROTECT, related_name="users"
    )
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False, help_text=_("Can open the Django admin."))

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        ordering = ["full_name"]
        permissions = [("reset_password", "Can reset another user's password (super admin)")]

    def __str__(self) -> str:
        return self.full_name or self.email

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Store the email in lower case so sign-in is case-insensitive."""
        self.email = (self.email or "").strip().lower()
        super().save(*args, **kwargs)

    def get_full_name(self) -> str:
        """Return the display name."""
        return self.full_name

    def get_short_name(self) -> str:
        """Return the first name."""
        return self.full_name.split(" ")[0] if self.full_name else self.email

    @property
    def branch(self) -> Any:
        """The user's branch (None for users without a staff profile)."""
        profile = getattr(self, "staff_profile", None)
        return profile.branch if profile else None


class Role(TimeStampedModel, AuditedModel):
    """A named set of module actions (its group) plus a data level per module."""

    name = models.CharField(max_length=80, unique=True)
    group = models.OneToOneField(Group, on_delete=models.PROTECT, related_name="role")
    discount_limit_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
    )
    is_system = models.BooleanField(default=False)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(discount_limit_percent__gte=0) & Q(discount_limit_percent__lte=100),
                name="users_role_discount_limit_range",
            )
        ]

    def __str__(self) -> str:
        return self.name


class RoleModuleScope(TimeStampedModel):
    """How much data a role sees in one module."""

    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="module_scopes")
    module = models.CharField(max_length=20, choices=Module.choices)
    data_level = models.CharField(max_length=10, choices=DataLevel.choices, default=DataLevel.OWN)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["role", "module"], name="users_rolemodulescope_unique")
        ]

    def __str__(self) -> str:
        return f"{self.role}: {self.module} = {self.data_level}"


class StaffProfile(TimeStampedModel, AuditedModel):
    """Branch and reporting line of a staff member; `reports_to` defines TEAM."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="staff_profile"
    )
    branch = models.ForeignKey("company.Branch", on_delete=models.PROTECT, related_name="staff")
    reports_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="direct_reports",
    )
    designation = models.CharField(max_length=100, blank=True)

    def __str__(self) -> str:
        return f"{self.user} ({self.branch.code})"

    def clean(self) -> None:
        """Refuse a reporting line that loops back to this user."""
        if self.reports_to_id is None:
            return
        seen = {self.user_id}
        manager_id: int | None = self.reports_to_id
        while manager_id is not None:
            if manager_id in seen:
                raise ValidationError({"reports_to": _("This reporting line would create a loop.")})
            seen.add(manager_id)
            manager_id = (
                StaffProfile.objects.filter(user_id=manager_id)
                .values_list("reports_to_id", flat=True)
                .first()
            )

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Validate the reporting line before saving."""
        self.clean()
        super().save(*args, **kwargs)
