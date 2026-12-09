"""Vendor pages (contracts/routes.md Vendors)."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View

from core.constants import PAGE_SIZE
from core.exceptions import DomainError
from core.mixins import ModulePermissionRequiredMixin
from vendors import services
from vendors.constants import VendorType
from vendors.forms import NewVendorForm, SettleRefundForm, VendorForm, VendorPaymentForm
from vendors.models import Vendor, VendorPayment


class VendorListView(ModulePermissionRequiredMixin, View):
    """Directory with balance owed and pending refunds (cost figures only with `view_cost_price`)."""

    permission_required = "vendors.view_vendor"

    def get(self, request: HttpRequest) -> HttpResponse:
        """List, with a dues summary strip and All / With dues / Overdue tabs for cost viewers."""
        from django.core.paginator import Paginator

        g = request.GET
        qs = Vendor.objects.all()
        if g.get("q"):
            qs = qs.filter(name__icontains=g["q"])
        if g.get("type"):
            qs = qs.filter(vendor_type=g["type"])
        show_cost = request.user.has_perm("sales.view_cost_price")
        context: dict[str, Any] = {"types": VendorType.choices, "show_cost": show_cost}
        if show_cost:
            overview = services.dues_overview(timezone.localdate())
            open_ids = list(overview.by_vendor)
            late_ids = [pk for pk, s in overview.by_vendor.items() if s.overdue_count]
            context["overview"] = overview
            context["due_tabs"] = [
                {"key": "", "label": _("All"), "count": qs.count()},
                {
                    "key": "open",
                    "label": _("With dues"),
                    "count": qs.filter(pk__in=open_ids).count(),
                },
                {
                    "key": "overdue",
                    "label": _("Overdue"),
                    "count": qs.filter(pk__in=late_ids).count(),
                },
            ]
            if g.get("due") == "open":
                qs = qs.filter(pk__in=open_ids)
            elif g.get("due") == "overdue":
                qs = qs.filter(pk__in=late_ids)
        page = Paginator(qs.order_by("name"), PAGE_SIZE).get_page(g.get("page"))
        balances = services.balances_for(list(page.object_list)) if show_cost else {}
        by_vendor = context["overview"].by_vendor if show_cost else {}
        rows = [
            {"vendor": v, "balance": balances.get(v.pk), "dues": by_vendor.get(v.pk)}
            for v in page.object_list
        ]
        context.update({"page_obj": page, "rows": rows, "active_filters": _active_filters(g)})
        return render(request, "vendors/vendor_list.html", context)


def _active_filters(params: Any) -> list[tuple[str, str]]:
    """(label, query string without that filter) for the search and type filters in use."""
    chips = []
    if params.get("q"):
        chips.append((f"“{params['q'].strip()}”", "q"))
    if params.get("type"):
        chips.append((str(dict(VendorType.choices).get(params["type"], params["type"])), "type"))
    result = []
    for label, key in chips:
        rest = params.copy()
        rest.pop(key, None)
        rest.pop("page", None)
        result.append((label, f"?{rest.urlencode()}"))
    return result


class VendorCreateView(ModulePermissionRequiredMixin, View):
    """Create with optional opening balance."""

    permission_required = "vendors.add_vendor"

    def get(self, request: HttpRequest) -> HttpResponse:
        """Form."""
        return render(
            request, "vendors/vendor_form.html", {"form": NewVendorForm(), "is_new": True}
        )

    def post(self, request: HttpRequest) -> HttpResponse:
        """Save."""
        form = NewVendorForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            data = {k: d[k] for k in VendorForm.Meta.fields}
            opening = None
            if d.get("opening_direction"):
                opening = {
                    "direction": d["opening_direction"],
                    "amount": d["opening_amount"],
                    "as_of_date": d["opening_as_of"],
                    "note": d.get("opening_note", ""),
                }
            vendor = services.create_vendor(data, opening, request.user)
            messages.success(request, _("Vendor created."))
            return (
                redirect("vendors:detail", pk=vendor.pk)
                if request.user.has_perm("sales.view_cost_price")
                else redirect("vendors:list")
            )
        return render(request, "vendors/vendor_form.html", {"form": form, "is_new": True})


class VendorEditView(ModulePermissionRequiredMixin, View):
    """Edit details."""

    permission_required = "vendors.change_vendor"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Form."""
        vendor = get_object_or_404(Vendor, pk=pk)
        return render(
            request,
            "vendors/vendor_form.html",
            {"form": VendorForm(instance=vendor), "vendor": vendor},
        )

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Save."""
        vendor = get_object_or_404(Vendor, pk=pk)
        form = VendorForm(request.POST, instance=vendor)
        if form.is_valid():
            form.save()
            messages.success(request, _("Vendor saved."))
            return redirect("vendors:list")
        return render(request, "vendors/vendor_form.html", {"form": form, "vendor": vendor})


class VendorDetailView(ModulePermissionRequiredMixin, View):
    """Balance, dues, pending refunds and the ledger with running balance."""

    permission_required = ("vendors.view_vendor", "sales.view_cost_price")

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Vendor page."""
        from sales.services import pending_vendor_refunds

        vendor = get_object_or_404(Vendor, pk=pk)
        today = timezone.localdate()
        vendor_dues = services.dues(vendor)
        context = {
            "vendor": vendor,
            "today": today,
            "balance": services.vendor_balance(vendor),
            "dues": vendor_dues,
            "summary": services.dues_summary(vendor_dues, today),
            "pending": pending_vendor_refunds(vendor),
            "page_obj": services.vendor_ledger(vendor, request.GET.get("page")),
            "payments": VendorPayment.objects.filter(vendor=vendor).select_related(
                "paying_account"
            )[:20],
        }
        return render(request, "vendors/vendor_detail.html", context)


class VendorPaymentView(ModulePermissionRequiredMixin, View):
    """Record a payment; optional allocation to unpaid lines."""

    permission_required = "vendors.add_vendorpayment"

    def _render(
        self, request: HttpRequest, vendor: Vendor, form: VendorPaymentForm
    ) -> HttpResponse:
        today = timezone.localdate()
        vendor_dues = services.dues(vendor)
        return render(
            request,
            "vendors/payment_form.html",
            {
                "vendor": vendor,
                "form": form,
                "dues": vendor_dues,
                "summary": services.dues_summary(vendor_dues, today),
                "today": today,
            },
        )

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Form."""
        vendor = get_object_or_404(Vendor, pk=pk)
        return self._render(
            request,
            vendor,
            VendorPaymentForm(initial={"paid_on": timezone.localdate(), "method": "BANK_TRANSFER"}),
        )

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Save."""
        vendor = get_object_or_404(Vendor, pk=pk)
        form = VendorPaymentForm(request.POST)
        if form.is_valid():
            allocations = [
                {"line": int(key.removeprefix("alloc_")), "amount": value}
                for key, value in request.POST.items()
                if key.startswith("alloc_") and value
            ]
            try:
                payment = services.record_vendor_payment(
                    vendor, form.cleaned_data, allocations, request.user
                )
            except (DomainError, ValueError) as err:
                form.add_error(None, getattr(err, "message", str(err)))
            else:
                messages.success(
                    request, _("Vendor payment %(n)s recorded.") % {"n": payment.number}
                )
                return (
                    redirect("vendors:detail", pk=vendor.pk)
                    if request.user.has_perm("sales.view_cost_price")
                    else redirect("vendors:list")
                )
        return self._render(request, vendor, form)


class SettleRefundView(ModulePermissionRequiredMixin, View):
    """Mark a vendor refund received or adjusted."""

    permission_required = "vendors.settle_vendor_refund"

    def _refund(self, pk: Any) -> Any:
        from sales.services import pending_vendor_refunds

        return get_object_or_404(pending_vendor_refunds(), pk=pk)

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Form."""
        refund = self._refund(pk)
        return render(
            request,
            "vendors/refund_settle.html",
            {
                "refund": refund,
                "form": SettleRefundForm(initial={"settled_on": timezone.localdate()}),
            },
        )

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Settle."""
        refund = self._refund(pk)
        form = SettleRefundForm(request.POST)
        if form.is_valid():
            try:
                services.settle_vendor_refund(
                    refund, form.cleaned_data["mode"], form.cleaned_data, request.user
                )
            except DomainError as err:
                form.add_error(None, err.message)
            else:
                messages.success(request, _("Vendor refund settled."))
                return redirect("vendors:dues")
        return render(request, "vendors/refund_settle.html", {"refund": refund, "form": form})


class DuesView(ModulePermissionRequiredMixin, View):
    """All vendors: unpaid costs oldest due first + pending vendor refunds."""

    permission_required = ("vendors.view_vendor", "sales.view_cost_price")

    def get(self, request: HttpRequest) -> HttpResponse:
        """Dues list with the same summary strip as the directory."""
        from sales.services import pending_vendor_refunds

        today = timezone.localdate()
        overview = services.dues_overview(today)
        return render(
            request,
            "vendors/dues.html",
            {
                "overview": overview,
                "dues": overview.rows,
                "pending": pending_vendor_refunds(),
                "today": today,
            },
        )
