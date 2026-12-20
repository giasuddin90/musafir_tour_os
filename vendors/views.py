"""Vendor pages (contracts/routes.md Vendors)."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View

from core.constants import PAGE_SIZE, ServiceType
from core.charts import pie_data
from core.exceptions import DomainError
from core.http import redirect_to_next, safe_next_url
from core.mixins import ModulePermissionRequiredMixin
from vendors import services
from vendors.constants import VENDOR_TYPE_ICONS, VendorType
from vendors.forms import NewVendorForm, SettleRefundForm, VendorForm, VendorPaymentForm
from vendors.models import Vendor


class VendorListView(ModulePermissionRequiredMixin, View):
    """Directory: who each vendor is, how to reach them and what they supply.

    Money per vendor (balances, dues, refunds) lives on the vendor dues page and each vendor's
    page; the list shows only the pending dues total, as a link to the dues page.
    """

    permission_required = "vendors.view_vendor"
    STATUSES = {"active": True, "inactive": False}

    def get(self, request: HttpRequest) -> HttpResponse:
        """List with name search and type, service and status filters."""
        from django.core.paginator import Paginator
        from django.db.models import Count, Q

        from sales.services import vendor_ids_supplying, vendor_services

        from core.features import is_on

        g = request.GET
        today = timezone.localdate()
        qs = Vendor.objects.all()
        # Counted before the filters: the status cards are the filter, not its result.
        counts = qs.aggregate(
            total=Count("pk"),
            active=Count("pk", filter=Q(is_active=True)),
            inactive=Count("pk", filter=Q(is_active=False)),
            types=Count("vendor_type", distinct=True),
            new=Count("pk", filter=Q(created_at__date__gte=today.replace(day=1))),
        )
        show_cost = request.user.has_perm("sales.view_cost_price")
        # The third card: what Musafir still owes, for staff who may see costs and the dues page.
        dues = (
            services.dues_summary(services.dues(today=today), today)
            if show_cost and is_on("vendors:dues")
            else None
        )
        if g.get("q"):
            qs = qs.filter(name__icontains=g["q"])
        if g.get("type"):
            qs = qs.filter(vendor_type=g["type"])
        if g.get("service"):
            qs = qs.filter(pk__in=vendor_ids_supplying(g["service"]))
        status = g.get("status", "")
        status = status if status in self.STATUSES else ""
        if status:
            qs = qs.filter(is_active=self.STATUSES[status])
        page = Paginator(qs.order_by("name"), PAGE_SIZE).get_page(g.get("page"))
        services_by_vendor = vendor_services([v.pk for v in page.object_list])
        rows = [
            {
                "vendor": v,
                "icon": VENDOR_TYPE_ICONS.get(v.vendor_type, "briefcase"),
                "services": services_by_vendor.get(v.pk, []),
            }
            for v in page.object_list
        ]
        context = {
            "types": VendorType.choices,
            "service_types": ServiceType.choices,
            "status": status,
            "counts": counts,
            "dues": dues,
            "show_cost": show_cost,
            "page_obj": page,
            "rows": rows,
            "active_filters": _active_filters(g),
        }
        return render(request, "vendors/vendor_list.html", context)


def _active_filters(params: Any) -> list[tuple[str, str]]:
    """(label, query string without that filter) for the search and type filters in use."""
    chips = []
    if params.get("q"):
        chips.append((f"“{params['q'].strip()}”", "q"))
    if params.get("type"):
        chips.append((str(dict(VendorType.choices).get(params["type"], params["type"])), "type"))
    if params.get("service"):
        chips.append((str(dict(ServiceType.choices).get(params["service"], "")), "service"))
    if params.get("status") in VendorListView.STATUSES:
        chips.append((params["status"], "status"))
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
            {
                "form": VendorForm(instance=vendor),
                "vendor": vendor,
                "can_delete": services.can_delete_vendor(vendor),
            },
        )

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Save."""
        vendor = get_object_or_404(Vendor, pk=pk)
        form = VendorForm(request.POST, instance=vendor)
        if form.is_valid():
            form.save()
            messages.success(request, _("Vendor saved."))
            return (
                redirect("vendors:detail", pk=vendor.pk)
                if request.user.has_perm("sales.view_cost_price")
                else redirect("vendors:list")
            )
        return render(
            request,
            "vendors/vendor_form.html",
            {"form": form, "vendor": vendor, "can_delete": services.can_delete_vendor(vendor)},
        )


class VendorDeleteView(ModulePermissionRequiredMixin, View):
    """Soft-delete a vendor with no history (POST only); the edit page asks first."""

    permission_required = "vendors.delete_vendor"
    http_method_names = ["post"]

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Delete, or explain why it can't be."""
        vendor = get_object_or_404(Vendor, pk=pk)
        try:
            services.delete_vendor(vendor, request.user)
        except DomainError as err:
            messages.error(request, err.message)
            return redirect("vendors:edit", pk=vendor.pk)
        messages.success(request, _("Vendor deleted."))
        return redirect("vendors:list")


class VendorDetailView(ModulePermissionRequiredMixin, View):
    """Profile and services first, then three figures, dues beside refunds, and the ledger."""

    permission_required = ("vendors.view_vendor", "sales.view_cost_price")

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Vendor page."""
        from sales.services import pending_vendor_refunds, vendor_invoice_count, vendor_services

        from django.core.paginator import Paginator

        vendor = get_object_or_404(Vendor, pk=pk)
        today = timezone.localdate()
        g = request.GET
        vendor_dues = services.dues(vendor)
        # Dues and refunds page on their own (`dues_page`, `refunds_page`), so the ledger's
        # `page` is untouched and neither card grows past ten rows.
        dues_page = Paginator(vendor_dues, PAGE_SIZE).get_page(g.get("dues_page"))
        refunds_page = Paginator(pending_vendor_refunds(vendor), PAGE_SIZE).get_page(
            g.get("refunds_page")
        )
        context = {
            "vendor": vendor,
            "today": today,
            "services": vendor_services([vendor.pk]).get(vendor.pk, []),
            "invoice_count": vendor_invoice_count(vendor),
            "balance": services.vendor_balance(vendor),
            "dues": dues_page.object_list,
            "dues_page": dues_page,
            "summary": services.dues_summary(vendor_dues, today),
            "pending": refunds_page.object_list,
            "refunds_page": refunds_page,
            "page_obj": services.vendor_ledger(vendor, g.get("page"), PAGE_SIZE),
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
    """Mark a vendor refund received or adjusted; back to `next` (refund pages), else the dues."""

    permission_required = "vendors.settle_vendor_refund"

    def _refund(self, pk: Any) -> Any:
        from sales.services import pending_vendor_refunds

        return get_object_or_404(pending_vendor_refunds(), pk=pk)

    def _render(self, request: HttpRequest, refund: Any, form: SettleRefundForm) -> HttpResponse:
        back = safe_next_url(request)
        return render(
            request,
            "vendors/refund_settle.html",
            {
                "refund": refund,
                "form": form,
                "next": back,
                "cancel_url": back or reverse("vendors:dues"),
            },
        )

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Form: received as money by bank transfer, dated today."""
        refund = self._refund(pk)
        initial = {
            "mode": "RECEIVED",
            "method": "BANK_TRANSFER",
            "settled_on": timezone.localdate(),
        }
        return self._render(request, refund, SettleRefundForm(initial=initial))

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
                return redirect_to_next(request, "vendors:dues")
        return self._render(request, refund, form)


class DuesView(ModulePermissionRequiredMixin, View):
    """All vendors: unpaid costs oldest due first + pending vendor refunds.

    The summary cards filter the page (`?show=upcoming|overdue|soon|refunds`; `unpaid` is every
    cost, from the costs' "View all" link); a second click on the active card clears it. Both
    lists are always on the page: the one the filter picks is shown in full, ten a page, the
    other stays as a short preview with its own "View all" link.
    """

    permission_required = ("vendors.view_vendor", "sales.view_cost_price")
    FILTERS = ("unpaid", "upcoming", "overdue", "soon", "refunds")
    PREVIEW_SIZE = 10
    PREVIEW_REFUNDS = 5

    def get(self, request: HttpRequest) -> HttpResponse:
        """Dues list with the summary cards as filters."""
        from django.core.paginator import Paginator

        from sales.services import pending_vendor_refunds

        today = timezone.localdate()
        show = request.GET.get("show", "")
        show = show if show in self.FILTERS else ""
        costs_open = show not in ("", "refunds")
        refunds_open = show == "refunds"
        overview = services.dues_overview(today)
        rows = services.filter_dues(overview.rows, show if costs_open else "", today)
        per_page = PAGE_SIZE if costs_open else self.PREVIEW_SIZE
        page = Paginator(rows, per_page).get_page(request.GET.get("page") if costs_open else 1)
        # Refunds open: paged like the costs (only one list is open, so both use `page`).
        refunds = pending_vendor_refunds()
        refunds_page = (
            Paginator(refunds, PAGE_SIZE).get_page(request.GET.get("page"))
            if refunds_open
            else None
        )
        owed_pie = pie_data(services.owed_by_vendor(rows), money=True)
        return render(
            request,
            "vendors/dues.html",
            {
                "overview": overview,
                "show": show,
                "costs_open": costs_open,
                "refunds_open": refunds_open,
                "page_obj": page,
                "dues": page.object_list,
                "shown": services.dues_summary(rows, today),
                "owed_pie": owed_pie,
                "owed_rows": list(
                    zip(owed_pie["labels"], owed_pie["texts"], owed_pie["shares"], strict=True)
                ),
                "pending": (
                    refunds_page.object_list if refunds_page else refunds[: self.PREVIEW_REFUNDS]
                ),
                "refunds_page": refunds_page,
                "today": today,
            },
        )
