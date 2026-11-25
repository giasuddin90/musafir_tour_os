"""Duplicate resolution (FR-018): merge or mark not-duplicate; never automatic."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views import View

from core.exceptions import DomainError
from core.mixins import ModulePermissionRequiredMixin
from customers import services
from customers.constants import DuplicateStatus
from customers.models import Customer, DuplicateFlag


class DuplicateListView(ModulePermissionRequiredMixin, View):
    """Open duplicate flags."""

    permission_required = "customers.merge_customer"

    def get(self, request: HttpRequest) -> HttpResponse:
        """List."""
        flags = DuplicateFlag.objects.filter(status=DuplicateStatus.OPEN).select_related(
            "customer_a", "customer_b"
        )
        return render(request, "customers/duplicates.html", {"flags": flags})


class MergeView(ModulePermissionRequiredMixin, View):
    """POST merge: keep the chosen customer."""

    permission_required = "customers.merge_customer"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Merge."""
        flag = get_object_or_404(DuplicateFlag, pk=pk, status=DuplicateStatus.OPEN)
        keep = request.POST.get("keep")
        survivor = flag.customer_a if str(flag.customer_a_id) == keep else flag.customer_b
        duplicate = flag.customer_b if survivor == flag.customer_a else flag.customer_a
        try:
            services.merge_customers(
                Customer.objects.get(pk=survivor.pk),
                Customer.objects.get(pk=duplicate.pk),
                request.user,
            )
            messages.success(request, _("Customers merged."))
        except DomainError as err:
            messages.error(request, err.message)
        return redirect("customers:duplicates")


class NotDuplicateView(ModulePermissionRequiredMixin, View):
    """POST not-duplicate."""

    permission_required = "customers.merge_customer"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Close the flag."""
        flag = get_object_or_404(DuplicateFlag, pk=pk, status=DuplicateStatus.OPEN)
        services.resolve_not_duplicate(flag, request.user)
        messages.success(request, _("Marked as not a duplicate."))
        return redirect("customers:duplicates")


__all__: list[Any] = ["DuplicateListView", "MergeView", "NotDuplicateView"]
