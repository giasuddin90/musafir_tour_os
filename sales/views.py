"""Invoice pages (contracts/routes.md Sales; research R19). Everything works as plain form posts."""

from __future__ import annotations

import uuid
from typing import Any

from django.contrib import messages
from django.db.models import Q
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import ListView

from core.constants import PAGE_SIZE, ServiceType
from core.exceptions import DomainError
from core.mixins import ModulePermissionRequiredMixin
from core.money import ZERO
from sales import services
from sales.constants import InvoiceState, InvoiceStatus
from sales.forms import (
    CancelForm,
    InvoiceHeaderForm,
    LineFormSet,
    PaymentPanelForm,
    RefundForm,
    ReissueForm,
    SendForm,
    VendorCostForm,
)
from sales.amounts import paid_percent, profit_margin
from sales.line_details import detail_rows
from sales.models import Invoice, InvoiceLine
from sales.querysets import invoice_summary

CUSTOMER_CHOICES = 50  # recent customers listed in the invoice's customer dropdown


def _is_uuid(value: str) -> bool:
    """True when `value` is a UUID (customer ids are UUIDs; anything else is not chosen)."""
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


def scoped_invoice(request: HttpRequest, pk: Any) -> Invoice:
    """An invoice inside the user's data level, else 404."""
    return get_object_or_404(
        Invoice.objects.visible_to(request.user).select_related("customer", "owner", "lead"),
        pk=pk,
    )


def scoped_line(request: HttpRequest, pk: Any, line_id: int) -> InvoiceLine:
    """A line of a scoped invoice."""
    invoice = scoped_invoice(request, pk)
    return get_object_or_404(invoice.lines.select_related("invoice", "vendor"), pk=line_id)


class InvoiceListView(ModulePermissionRequiredMixin, ListView):
    """Invoices with figure cards, a filter bar and search by number, customer, PNR or ticket."""

    permission_required = "sales.view_invoice"
    template_name = "sales/invoice_list.html"
    paginate_by = PAGE_SIZE
    # Status filter values beyond the stored statuses; old links send ?outstanding=1 / ?overdue=1.
    MONEY_STATUSES = ("outstanding", "overdue")

    def _status(self) -> str:
        """The status filter in use: a money status, an invoice status or ""."""
        g = self.request.GET
        status = g.get("status", "")
        if status in self.MONEY_STATUSES or status in InvoiceStatus.values:
            return status
        if g.get("overdue"):
            return "overdue"
        if g.get("outstanding"):
            return "outstanding"
        return ""

    def get_queryset(self) -> Any:
        """Scoped, annotated, filtered."""
        g = self.request.GET
        qs = self._base()
        status = self._status()
        if status == "outstanding":
            qs = qs.filter(state=InvoiceState.CONFIRMED, balance_due__gt=0)
        elif status == "overdue":
            qs = qs.filter(is_overdue=True)
        elif status:
            qs = qs.filter(status=status)
        if g.get("service"):
            qs = qs.filter(lines__service_type=g["service"]).distinct()
        if g.get("owner"):
            qs = qs.filter(owner_id=g["owner"])
        if g.get("date_from"):
            qs = qs.filter(issue_date__gte=g["date_from"])
        if g.get("date_to"):
            qs = qs.filter(issue_date__lte=g["date_to"])
        if g.get("cost_missing"):
            qs = qs.filter(lines__vendor__isnull=False, lines__vendor_cost__isnull=True).distinct()
        q = (g.get("q") or "").strip()
        if q:
            qs = qs.filter(
                Q(number__icontains=q)
                | Q(customer__name__icontains=q)
                | Q(lines__pnr__iexact=q)
                | Q(lines__ticket_no__iexact=q)
            ).distinct()
        return qs.order_by("-issue_date", "-created_at")

    def _base(self) -> Any:
        """Every invoice this user may see, with derived totals."""
        return (
            Invoice.objects.visible_to(self.request.user)
            .with_totals()
            .select_related("customer", "owner")
        )

    def _active_filters(self) -> list[tuple[str, str]]:
        """(label, link without that filter) for each filter in use."""
        return [(label, self._without(key)) for label, key in self._filter_labels()]

    def _without(self, key: str) -> str:
        """This page's query string minus one filter (and the page number)."""
        params = self.request.GET.copy()
        params.pop(key, None)
        params.pop("page", None)
        return f"?{params.urlencode()}"

    def _filter_labels(self) -> list[tuple[str, str]]:
        """(label, query parameter) for each filter in use."""
        g = self.request.GET
        labels: list[tuple[str, str]] = []
        if g.get("q"):
            labels.append((f"“{g['q'].strip()}”", "q"))
        status = self._status()
        if status:
            names = {"outstanding": _("Outstanding"), "overdue": _("Overdue")}
            names.update({k: str(v) for k, v in InvoiceStatus.choices})
            key = "status" if g.get("status") == status else status
            labels.append((str(names[status]), key))
        if g.get("service"):
            labels.append(
                (str(dict(ServiceType.choices).get(g["service"], g["service"])), "service")
            )
        if g.get("owner"):
            labels.append((_("One sales person"), "owner"))
        if g.get("date_from"):
            labels.append((_("From %(d)s") % {"d": g["date_from"]}, "date_from"))
        if g.get("date_to"):
            labels.append((_("To %(d)s") % {"d": g["date_to"]}, "date_to"))
        if g.get("cost_missing"):
            labels.append((_("Vendor cost missing"), "cost_missing"))
        return labels

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Filter choices, figure cards and one row per invoice with its services."""
        ctx = super().get_context_data(**kwargs)
        today = timezone.localdate()
        month_start = today.replace(day=1)
        g = self.request.GET
        page = list(ctx["page_obj"].object_list)
        services_by_invoice = line_services([inv.pk for inv in page])
        ctx.update(
            {
                "statuses": [(v, label) for v, label in InvoiceStatus.choices],
                "services": ServiceType.choices,
                "status": self._status(),
                "today": today,
                "month_start": month_start,
                "month_on": g.get("date_from") == month_start.isoformat()
                and g.get("date_to") == today.isoformat(),
                "summary": invoice_summary(self._base(), today),
                "active_filters": self._active_filters(),
                "rows": [
                    {"invoice": inv, **services_by_invoice.get(inv.pk, EMPTY_SERVICES)}
                    for inv in page
                ],
            }
        )
        return ctx


EMPTY_SERVICES: dict[str, Any] = {"service_type": "", "service_label": "", "service_count": 0}


def line_services(invoice_ids: list[Any]) -> dict[Any, dict[str, Any]]:
    """For each invoice: its first line's service type and label, and how many lines it has.

    One query for the whole page, so the list's query count does not grow with its rows.
    """
    labels = dict(ServiceType.choices)
    found: dict[Any, dict[str, Any]] = {}
    rows = InvoiceLine.objects.filter(invoice_id__in=invoice_ids).order_by("invoice_id", "pk")
    for invoice_id, service_type in rows.values_list("invoice_id", "service_type"):
        entry = found.setdefault(
            invoice_id,
            {
                "service_type": service_type,
                "service_label": labels.get(service_type, service_type),
                "service_count": 0,
            },
        )
        entry["service_count"] += 1
    return found


class InvoiceFormView(ModulePermissionRequiredMixin, View):
    """The single invoice screen: new (`?customer=` / `?lead=`) or edit a draft."""

    permission_required = "sales.add_invoice"

    def _context(self, request: HttpRequest, invoice: Invoice | None) -> dict[str, Any]:
        """Who the invoice is for.

        A draft and a lead fix the customer. A new invoice takes it from the dropdown
        (`customer`, also prefilled by `?customer=` from the customer profile); it may be empty
        until the form is sent, and one outside the user's data level counts as not chosen.
        """
        from crm.models import Lead
        from customers.models import Customer

        lead = None
        customer = None
        if invoice is not None:
            customer = invoice.customer
            lead = invoice.lead
        elif request.GET.get("lead") or request.POST.get("lead"):
            lead = get_object_or_404(
                Lead.objects.visible_to(request.user),
                pk=request.GET.get("lead") or request.POST.get("lead"),
            )
            if lead.customer is None:
                raise Http404
            customer = lead.customer
        elif request.method == "POST":
            cid = request.POST.get("customer", "")
            if _is_uuid(cid):
                customer = Customer.objects.visible_to(request.user).filter(pk=cid).first()
        elif request.GET.get("customer"):
            customer = get_object_or_404(
                Customer.objects.visible_to(request.user), pk=request.GET["customer"]
            )
        pickable = invoice is None and lead is None
        choices: list[Any] = []
        if pickable:
            choices = list(
                Customer.objects.visible_to(request.user).order_by("-updated_at")[:CUSTOMER_CHOICES]
            )
            if customer is not None and customer not in choices:
                choices.insert(0, customer)
        return {
            "customer": customer,
            "lead": lead,
            "invoice": invoice,
            "pickable": pickable,
            "customer_choices": choices,
            "show_cost": services.can_see_cost(request.user),
        }

    def _render(
        self,
        request: HttpRequest,
        ctx: dict[str, Any],
        header: Any,
        formset: Any,
        pay: Any,
        send: Any,
    ) -> HttpResponse:
        from sales.models import ServiceItem

        services_json = [
            {
                "id": s.pk,
                "name": s.name,
                "type": s.service_type,
                "price": "" if s.default_price is None else str(s.default_price),
                "vendor": str(s.default_vendor_id or ""),
            }
            for s in ServiceItem.objects.filter(is_active=True)
        ]
        return render(
            request,
            "sales/invoice_form.html",
            {
                **ctx,
                "header": header,
                "formset": formset,
                "pay_form": pay,
                "send_form": send,
                "services_json": services_json,
                **self._customer_facts(ctx["customer"]),
            },
        )

    @staticmethod
    def _customer_facts(customer: Any) -> dict[str, Any]:
        """What the chosen customer already owes, or the credit Musafir holds for them."""
        if customer is None:
            return {"owes": ZERO, "credit": ZERO}
        balance = services.customer_balances([customer])[customer.pk]
        return {"owes": max(balance, ZERO), "credit": services.customer_credit(customer)}

    def get(self, request: HttpRequest, pk: Any = None) -> HttpResponse:
        """Empty screen or the draft."""
        invoice = scoped_invoice(request, pk) if pk else None
        if invoice is not None and invoice.state != InvoiceState.DRAFT:
            raise Http404
        ctx = self._context(request, invoice)
        today = timezone.localdate()
        if invoice is None:
            header = InvoiceHeaderForm(initial={"issue_date": today, "due_date": today})
            initial = [{"quantity": 1, "discount": 0, "service_type": "AIR_TICKET"}]
        else:
            header = InvoiceHeaderForm(
                initial={
                    "issue_date": invoice.issue_date,
                    "due_date": invoice.due_date,
                    "notes": invoice.notes,
                }
            )
            initial = []
            for line in invoice.lines.all():
                row = {
                    "id": line.pk,
                    "service_item": line.service_item_id,
                    "service_type": line.service_type,
                    "description": line.description,
                    "travel_date": line.travel_date,
                    "travellers": list(line.travellers.all()),
                    "quantity": line.quantity,
                    "unit_price": line.unit_price,
                    "discount": line.discount,
                    "vendor": line.vendor_id,
                    "vendor_cost": line.vendor_cost,
                    "vendor_reference": line.vendor_reference,
                    "pnr": line.pnr,
                    "ticket_no": line.ticket_no,
                    **(line.details or {}),
                }
                initial.append(row)
        formset = LineFormSet(  # type: ignore[call-arg]
            initial=initial, prefix="lines", customer=ctx["customer"], show_cost=ctx["show_cost"]
        )
        return self._render(request, ctx, header, formset, PaymentPanelForm(), SendForm())

    def post(self, request: HttpRequest, pk: Any = None) -> HttpResponse:
        """Save as draft / save and send / save and receive payment."""
        invoice = scoped_invoice(request, pk) if pk else None
        if invoice is not None and invoice.state != InvoiceState.DRAFT:
            raise Http404
        if invoice is not None and not request.user.has_perm("sales.change_invoice"):
            raise Http404
        ctx = self._context(request, invoice)
        header = InvoiceHeaderForm(request.POST)
        formset = LineFormSet(  # type: ignore[call-arg]
            request.POST, prefix="lines", customer=ctx["customer"], show_cost=ctx["show_cost"]
        )
        pay = PaymentPanelForm(request.POST)
        send = SendForm(request.POST)
        action = request.POST.get("action", "draft")
        ctx["customer_error"] = (
            _("Choose the customer this invoice is for.") if ctx["customer"] is None else ""
        )
        valid = [f.is_valid() for f in (header, formset, pay, send)]
        if all(valid) and not ctx["customer_error"]:
            lines = [
                f.line_data()
                for f in formset.forms
                if f.cleaned_data and not f.cleaned_data.get("DELETE")
            ]
            data = {
                "customer": ctx["customer"],
                "lead": ctx["lead"],
                "lines": lines,
                "instalments": header.instalments(),
                **{k: header.cleaned_data.get(k) for k in ("issue_date", "due_date", "notes")},
            }
            try:
                from django.db import transaction

                with transaction.atomic():
                    saved = services.save_draft(data, request.user, invoice)
                    if action == "send":
                        services.confirm_invoice(
                            saved, request.user, send_via=send.channels() or ["WHATSAPP"]
                        )
                    elif action == "pay":
                        services.confirm_invoice(
                            saved,
                            request.user,
                            payment={
                                "amount": pay.cleaned_data.get("pay_amount"),
                                "method": pay.cleaned_data.get("pay_method") or "CASH",
                                "receiving_account": pay.cleaned_data.get("pay_account"),
                                "reference": pay.cleaned_data.get("pay_reference", ""),
                            },
                        )
            except DomainError as err:
                messages.error(request, err.message)
            else:
                messages.success(
                    request,
                    {
                        "draft": _("Draft saved."),
                        "send": _("Invoice confirmed and sent."),
                        "pay": _("Invoice confirmed and payment recorded."),
                    }.get(action, _("Saved.")),
                )
                return redirect("sales:invoice-detail", pk=saved.pk)
        return self._render(request, ctx, header, formset, pay, send)


class InvoiceDeleteView(ModulePermissionRequiredMixin, View):
    """POST delete a draft (soft)."""

    permission_required = "sales.delete_invoice"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Delete."""
        invoice = scoped_invoice(request, pk)
        try:
            services.delete_draft(invoice, request.user)
        except DomainError as err:
            messages.error(request, err.message)
            return redirect("sales:invoice-detail", pk=invoice.pk)
        messages.success(request, _("Draft deleted."))
        return redirect("sales:invoice-list")


class InvoiceConfirmView(ModulePermissionRequiredMixin, View):
    """POST confirm a draft (`action` = send | pay | none)."""

    permission_required = "sales.add_invoice"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Confirm."""
        invoice = scoped_invoice(request, pk)
        send = SendForm(request.POST)
        send.is_valid()
        try:
            services.confirm_invoice(
                invoice,
                request.user,
                send_via=send.channels() if request.POST.get("action") == "send" else None,
            )
            messages.success(request, _("Invoice confirmed."))
        except DomainError as err:
            messages.error(request, err.message)
        return redirect("sales:invoice-detail", pk=invoice.pk)


class InvoiceDetailView(ModulePermissionRequiredMixin, View):
    """Status, balance, payments and each line as a card with history and actions."""

    permission_required = "sales.view_invoice"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Detail."""
        invoice = scoped_invoice(request, pk)
        lines = list(
            invoice.lines.prefetch_related("reissues", "refunds", "travellers").select_related(
                "vendor"
            )
        )
        cards = []
        for line in lines:
            amounts = line.amounts
            history = (
                [
                    {
                        "at": line.invoice.confirmed_at or line.created_at,
                        "title": _("Confirmed"),
                        "text": "",
                    }
                ]
                if invoice.confirmed_at
                else []
            )
            for reissue in line.reissues.all():
                history.append(
                    {
                        "at": reissue.created_at,
                        "title": _("Reissued"),
                        "text": f"{reissue.reason} · {reissue.old_details.get('travel_date') or ''}"
                        f" → {reissue.new_details.get('travel_date') or ''}",
                        "user": reissue.created_by,
                    }
                )
            for refund in line.refunds.all():
                history.append(
                    {
                        "at": refund.approved_at or refund.created_at,
                        "title": _("Refund %(s)s") % {"s": refund.get_status_display().lower()},
                        "text": refund.reason,
                        "user": refund.approved_by or refund.requested_by,
                    }
                )
            history.sort(key=lambda e: e["at"])  # type: ignore[arg-type,return-value]
            expenses = (
                list(line.expenses.filter(deleted_at__isnull=True))
                if hasattr(line, "expenses")
                else []
            )
            cards.append(
                {
                    "line": line,
                    "amounts": amounts,
                    "details": detail_rows(line),
                    "history": history,
                    "expenses": expenses,
                }
            )
        payments = invoice.allocations.select_related("payment").order_by("payment__received_on")
        totals = invoice.totals
        show_cost = services.can_see_cost(request.user)
        context = {
            "invoice": invoice,
            "totals": totals,
            "paid_percent": paid_percent(totals),
            "margin": profit_margin(totals) if show_cost else None,
            "cards": cards,
            "payments": payments,
            "show_cost": show_cost,
            "send_form": SendForm(),
            "today": timezone.localdate(),
            "instalments": invoice.instalments.all(),
            "history": invoice_history(invoice),
        }
        return render(request, "sales/invoice_detail.html", context)


# Fields whose change is its own history entry, not a plain "Draft edited".
SHARE_FIELDS = {"share_token_issued_at"}


def invoice_history(invoice: Invoice) -> list[dict[str, Any]]:
    """The invoice's own audit entries, newest first: created, edited, confirmed, cancelled.

    Changes to each service (reissues, refunds) are in that service's card; payments are in the
    payments card.
    """
    from audit.constants import AuditAction
    from audit.services import history_for

    labels = {f.name: f.verbose_name for f in Invoice._meta.get_fields() if f.concrete}
    entries = []
    for entry in history_for(invoice)[:20]:
        changes = entry.changes or {}
        title, text = _("Draft edited"), ""
        if entry.action == AuditAction.CREATE:
            title = _("Draft created")
        elif entry.action == AuditAction.DELETE:
            title = _("Deleted")
        elif "state" in changes:
            new_state = (changes["state"] or [None, None])[-1]
            if new_state == InvoiceState.CONFIRMED:
                title, text = _("Confirmed"), str(changes.get("number", ["", ""])[-1] or "")
            else:
                title, text = _("Cancelled"), invoice.cancel_reason
        elif set(changes) <= SHARE_FIELDS:
            title = _("Link sent to the customer")
        else:
            text = ", ".join(
                str(labels[name]).capitalize()
                for name in changes
                if name in labels and name not in SHARE_FIELDS and name != "updated_at"
            )
        entries.append({"at": entry.created_at, "title": title, "text": text, "user": entry.actor})
    return entries


class InvoicePrintView(ModulePermissionRequiredMixin, View):
    """One print layout; never vendor, cost or profit (FR-038)."""

    permission_required = "sales.view_invoice"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Print page."""
        invoice = scoped_invoice(request, pk)
        return render(request, "sales/print/invoice.html", print_context(invoice))


def print_context(invoice: Invoice) -> dict[str, Any]:
    """Shared by print and share pages."""
    lines = []
    for line in invoice.lines.prefetch_related("reissues", "refunds", "travellers"):
        lines.append(
            {
                "line": line,
                "amounts": line.amounts,
                "details": detail_rows(line),
                "travellers": list(line.travellers.all()),
            }
        )
    return {"invoice": invoice, "totals": invoice.totals, "lines": lines}


class InvoiceShareView(ModulePermissionRequiredMixin, View):
    """POST share the signed link by WhatsApp / SMS / email."""

    permission_required = "sales.view_invoice"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Share."""
        invoice = scoped_invoice(request, pk)
        if invoice.state != InvoiceState.CONFIRMED:
            messages.error(request, _("Only confirmed invoices can be shared."))
            return redirect("sales:invoice-detail", pk=invoice.pk)
        form = SendForm(request.POST)
        form.is_valid()
        sent = services.share_document(invoice, form.channels() or ["WHATSAPP"], request.user)
        messages.success(request, _("Share link sent (%(n)s message(s)).") % {"n": len(sent)})
        return redirect("sales:invoice-detail", pk=invoice.pk)


class InvoiceCancelView(ModulePermissionRequiredMixin, View):
    """Cancel with reason and optional vendor cancellation charges per line."""

    permission_required = "sales.cancel_invoice"

    def _render(self, request: HttpRequest, invoice: Invoice, form: CancelForm) -> HttpResponse:
        lines = invoice.lines.filter(vendor__isnull=False)
        return render(
            request, "sales/cancel.html", {"invoice": invoice, "form": form, "vendor_lines": lines}
        )

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Form."""
        return self._render(request, scoped_invoice(request, pk), CancelForm())

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Cancel."""
        invoice = scoped_invoice(request, pk)
        form = CancelForm(request.POST)
        if form.is_valid():
            charges = {
                line.pk: request.POST.get(f"charge_{line.pk}") for line in invoice.lines.all()
            }
            try:
                services.cancel_invoice(invoice, form.cleaned_data["reason"], charges, request.user)
            except DomainError as err:
                form.add_error(None, err.message)
            else:
                messages.success(request, _("Invoice cancelled."))
                return redirect("sales:invoice-detail", pk=invoice.pk)
        return self._render(request, invoice, form)


class VendorCostView(ModulePermissionRequiredMixin, View):
    """Fill in or correct vendor, cost, reference and due date."""

    permission_required = "sales.view_cost_price"

    def has_permission(self) -> bool:
        """Cost visibility plus line or vendor change rights."""
        u = self.request.user
        return super().has_permission() and (
            u.has_perm("sales.change_invoiceline") or u.has_perm("vendors.change_vendor")
        )

    def get(self, request: HttpRequest, pk: Any, line_id: int) -> HttpResponse:
        """Form."""
        line = scoped_line(request, pk, line_id)
        form = VendorCostForm(
            initial={
                "vendor": line.vendor_id,
                "vendor_cost": line.vendor_cost,
                "vendor_reference": line.vendor_reference,
                "vendor_cost_due_date": line.vendor_cost_due_date,
            }
        )
        return render(request, "sales/vendor_cost.html", {"line": line, "form": form})

    def post(self, request: HttpRequest, pk: Any, line_id: int) -> HttpResponse:
        """Save (audited)."""
        line = scoped_line(request, pk, line_id)
        form = VendorCostForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            try:
                services.set_vendor_cost(
                    line,
                    d["vendor"],
                    d["vendor_cost"],
                    d.get("vendor_reference", ""),
                    d.get("vendor_cost_due_date"),
                    request.user,
                )
            except DomainError as err:
                form.add_error(None, err.message)
            else:
                messages.success(request, _("Vendor cost saved."))
                return redirect("sales:invoice-detail", pk=line.invoice_id)
        return render(request, "sales/vendor_cost.html", {"line": line, "form": form})


class ReissueView(ModulePermissionRequiredMixin, View):
    """Reissue form (a modal with JS; a plain page without)."""

    permission_required = "sales.reissue_invoiceline"

    def _render(self, request: HttpRequest, line: InvoiceLine, form: ReissueForm) -> HttpResponse:
        return render(
            request,
            "sales/modals/reissue.html",
            {"line": line, "form": form, "show_cost": services.can_see_cost(request.user)},
        )

    def get(self, request: HttpRequest, pk: Any, line_id: int) -> HttpResponse:
        """Form."""
        line = scoped_line(request, pk, line_id)
        return self._render(
            request,
            line,
            ReissueForm(
                initial={
                    "new_pnr": line.pnr,
                    "new_ticket_no": line.ticket_no,
                    "new_route": (line.details or {}).get("route", ""),
                    "new_travel_date": line.travel_date,
                }
            ),
        )

    def post(self, request: HttpRequest, pk: Any, line_id: int) -> HttpResponse:
        """Save."""
        line = scoped_line(request, pk, line_id)
        form = ReissueForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            new_details = {
                k: v
                for k, v in (
                    ("pnr", d.get("new_pnr")),
                    ("ticket_no", d.get("new_ticket_no")),
                    ("route", d.get("new_route")),
                )
                if v
            }
            try:
                services.reissue_line(
                    line,
                    {
                        "vendor_cost": d["vendor_cost"],
                        "customer_charge": d["customer_charge"],
                        "new_travel_date": d.get("new_travel_date"),
                        "new_details": new_details,
                        "reason": d["reason"],
                    },
                    request.user,
                )
            except DomainError as err:
                form.add_error(None, err.message)
            else:
                messages.success(request, _("Reissue recorded."))
                return redirect("sales:invoice-detail", pk=line.invoice_id)
        return self._render(request, line, form)


class RefundRequestView(ModulePermissionRequiredMixin, View):
    """Request a refund on one line."""

    permission_required = "sales.request_refund"

    def _render(self, request: HttpRequest, line: InvoiceLine, form: RefundForm) -> HttpResponse:
        return render(
            request,
            "sales/modals/refund.html",
            {"line": line, "form": form, "show_cost": services.can_see_cost(request.user)},
        )

    def get(self, request: HttpRequest, pk: Any, line_id: int) -> HttpResponse:
        """Form."""
        line = scoped_line(request, pk, line_id)
        return self._render(request, line, RefundForm())

    def post(self, request: HttpRequest, pk: Any, line_id: int) -> HttpResponse:
        """Request."""
        line = scoped_line(request, pk, line_id)
        form = RefundForm(request.POST)
        if form.is_valid():
            try:
                services.request_refund([line], form.cleaned_data, request.user)
            except DomainError as err:
                form.add_error(None, err.message)
            else:
                messages.success(request, _("Refund requested; it now needs approval."))
                return redirect("sales:invoice-detail", pk=line.invoice_id)
        return self._render(request, line, form)


class InvoiceRefundView(ModulePermissionRequiredMixin, View):
    """Request a refund for every line at once."""

    permission_required = "sales.request_refund"

    def _render(self, request: HttpRequest, invoice: Invoice, error: str = "") -> HttpResponse:
        lines = [
            {"line": ln, "amounts": ln.amounts}
            for ln in invoice.lines.all()
            if ln.amounts.status in ("CONFIRMED", "REISSUED")
        ]
        return render(
            request,
            "sales/refund_invoice.html",
            {
                "invoice": invoice,
                "lines": lines,
                "error": error,
                "show_cost": services.can_see_cost(request.user),
            },
        )

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Form."""
        return self._render(request, scoped_invoice(request, pk))

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Request for all open lines."""
        invoice = scoped_invoice(request, pk)
        lines = [ln for ln in invoice.lines.all() if ln.amounts.status in ("CONFIRMED", "REISSUED")]
        amounts = {
            ln.pk: {
                "vendor_refund_amount": request.POST.get(f"vendor_{ln.pk}") or "0",
                "refund_charge": request.POST.get(f"charge_{ln.pk}") or "0",
            }
            for ln in lines
        }
        try:
            services.request_refund(
                lines, {"reason": request.POST.get("reason", ""), "amounts": amounts}, request.user
            )
        except (DomainError, ValueError) as err:
            return self._render(request, invoice, getattr(err, "message", str(err)))
        messages.success(request, _("Refund requested for all lines."))
        return redirect("sales:invoice-detail", pk=invoice.pk)
