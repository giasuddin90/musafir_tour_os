"""Customer screens (contracts/routes.md Customers)."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.db.models import Q
from django.http import FileResponse, Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import ListView

from company.services import get_settings
from core.constants import PAGE_SIZE
from core.dates import add_months
from core.exceptions import DomainError
from core.mixins import ModulePermissionRequiredMixin
from customers import services
from customers.constants import (
    IDENTITY_DOC_TYPES,
    ConsentChannel,
    ConsentSource,
    CustomerSort,
    CustomerType,
    DuplicateStatus,
)
from customers.forms import (
    ConsentForm,
    CustomerForm,
    DocumentEditForm,
    DocumentUploadForm,
    NewCustomerForm,
    TravellerForm,
)
from customers.models import Customer, CustomerDocument, DuplicateFlag, Traveller
from customers.normalise import normalise_email, normalise_id, normalise_phone


def search_customers(qs: Any, q: str) -> Any:
    """Name contains; phone, email and passport match exactly after normalisation."""
    q = q.strip()
    if not q:
        return qs
    cond = Q(name__icontains=q)
    if any(ch.isdigit() for ch in q):
        phone = normalise_phone(q)
        if phone:
            cond |= Q(primary_phone=phone)
    if "@" in q:
        cond |= Q(email=normalise_email(q))
    ident = normalise_id(q)
    if ident:
        cond |= Q(travellers__passport_number=ident) | Q(travellers__nid_number=ident)
    return qs.filter(cond).distinct()


def scoped_customer(request: HttpRequest, pk: Any) -> Customer:
    """A customer inside the user's data level, else 404."""
    return get_object_or_404(Customer.objects.visible_to(request.user), pk=pk)


def documents_context(request: HttpRequest, customer: Customer) -> dict[str, Any]:
    """The customer's documents the user may see (identity types need their own permission)."""
    can_id = request.user.has_perm("customers.view_identity_documents")
    documents = customer.documents.select_related("uploaded_by")
    if not can_id:
        documents = documents.exclude(doc_type__in=IDENTITY_DOC_TYPES)
    return {"documents": documents, "can_view_identity": can_id, "today": timezone.localdate()}


def upload_page_context(request: HttpRequest, customer: Customer) -> dict[str, Any]:
    """The upload and edit pages' side panel: documents on file and their history."""
    context = documents_context(request, customer)
    context["history"] = services.document_history(customer, context["can_view_identity"])
    return context


def scoped_document(request: HttpRequest, customer: Customer, doc_pk: Any) -> CustomerDocument:
    """One of the customer's documents, or 404 when it is an identity type the user can't see."""
    document = get_object_or_404(CustomerDocument, pk=doc_pk, customer=customer)
    if document.doc_type in IDENTITY_DOC_TYPES and not request.user.has_perm(
        "customers.view_identity_documents"
    ):
        raise Http404
    return document


def upload_page_url(customer: Customer) -> str:
    """Where edits and deletions return: the upload page, with the list and its history."""
    return reverse("customers:document-upload", args=[customer.pk])


def filtered_customers(request: HttpRequest) -> Any:
    """Scoped customers after the list pane's search and type tab, in the chosen order."""
    qs = Customer.objects.visible_to(request.user).select_related("owner")
    qs = search_customers(qs, request.GET.get("q", ""))
    if request.GET.get("type"):
        qs = qs.filter(customer_type=request.GET["type"])
    return services.sort_customers(qs, request.GET.get("sort", ""))


def current_sort(request: HttpRequest) -> str:
    """The list pane's sort from the query string, recent activity when missing or unknown."""
    sort = request.GET.get("sort", "")
    return sort if sort in CustomerSort.values else CustomerSort.ACTIVITY


def customer_pane_context(request: HttpRequest) -> dict[str, Any]:
    """Search, type tabs, sort choices and the query string the list pane keeps between pages."""
    params = request.GET.copy()
    for key in list(params):
        if key not in ("q", "type", "sort") or not params.get(key):
            del params[key]
    current = params.get("type", "")
    tabs = []
    short: dict[str, Any] = {CustomerType.FAMILY: _("Family")}
    for value, label in [("", _("All")), *CustomerType.choices]:
        label = short.get(value, label)
        query = params.copy()
        query.pop("type", None)
        if value:
            query["type"] = value
        tabs.append({"label": label, "query": query.urlencode(), "active": current == value})
    open_duplicates = None
    if request.user.has_perm("customers.merge_customer"):
        open_duplicates = DuplicateFlag.objects.filter(status=DuplicateStatus.OPEN).count()
    return {
        "filter_qs": params.urlencode(),
        "type_tabs": tabs,
        "sort_choices": CustomerSort.choices,
        "current_sort": current_sort(request),
        "customer_total": Customer.objects.visible_to(request.user).count(),
        "open_duplicates": open_duplicates,
    }


def with_balances(request: HttpRequest, customers: Any) -> list[Customer]:
    """The list pane's rows, each with `pane_balance` (None when the user can't see sales)."""
    rows = list(customers)
    balances: dict[Any, Any] = {}
    if request.user.has_perm("sales.view_invoice"):
        from sales import services as sales

        balances = sales.customer_balances(rows)
    for customer in rows:
        setattr(customer, "pane_balance", balances.get(customer.pk))
    return rows


class CustomerListView(ModulePermissionRequiredMixin, ListView):
    """Customers in scope, searchable by name, phone, email or passport."""

    permission_required = "customers.view_customer"
    template_name = "customers/customer_list.html"
    paginate_by = PAGE_SIZE

    def get_queryset(self) -> Any:
        """Scoped, searched customers."""
        return filtered_customers(self.request)

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Tabs for the list pane, and each row's balance."""
        context = super().get_context_data(**kwargs)
        page = context["page_obj"]
        page.object_list = with_balances(self.request, page.object_list)
        return {**context, **customer_pane_context(self.request)}


PROFILE_TABS = ("bookings", "travellers", "documents", "timeline", "leads", "details")


class CustomerCreateView(ModulePermissionRequiredMixin, View):
    """Create with duplicate check and optional opening balance."""

    permission_required = "customers.add_customer"

    @staticmethod
    def _for_invoice(request: HttpRequest) -> bool:
        """Opened from the invoice's Bill to step (`then=invoice`) by someone who can invoice."""
        then = request.POST.get("then") or request.GET.get("then")
        return then == "invoice" and request.user.has_perm("sales.add_invoice")

    def _render(self, request: HttpRequest, form: NewCustomerForm, **extra: Any) -> HttpResponse:
        """The form page; from the invoice picker, Cancel and Save lead back to the invoice."""
        ctx = {"form": form, "is_new": True, "for_invoice": self._for_invoice(request), **extra}
        return render(request, "customers/customer_form.html", ctx)

    def get(self, request: HttpRequest) -> HttpResponse:
        """Form, prefilled with the name or phone searched on the invoice's Bill to step."""
        initial = {
            field: request.GET[key]
            for key, field in (("name", "name"), ("phone", "primary_phone"))
            if request.GET.get(key)
        }
        return self._render(request, NewCustomerForm(initial=initial))

    def post(self, request: HttpRequest) -> HttpResponse:
        """Save."""
        form = NewCustomerForm(request.POST)
        if form.is_valid():
            result = services.find_matches(
                phone=form.cleaned_data.get("primary_phone"), email=form.cleaned_data.get("email")
            )
            if result.customer_ids and not request.POST.get("confirm_duplicate"):
                matches = Customer.objects.filter(pk__in=result.customer_ids)
                return self._render(request, form, matches=matches)
            from django.db import transaction

            with transaction.atomic():
                customer = form.save(commit=False)
                customer.owner = request.user
                customer.save()
                if form.cleaned_data.get("opening_direction"):
                    services.create_opening_balance(
                        customer,
                        form.cleaned_data["opening_direction"],
                        form.cleaned_data["opening_amount"],
                        form.cleaned_data["opening_as_of"],
                        form.cleaned_data.get("opening_note", ""),
                        request.user,
                    )
                if result.customer_ids:
                    services.flag_conflicts(result, customer.pk)
            messages.success(request, _("Customer created."))
            if self._for_invoice(request):
                return redirect(f"{reverse('sales:invoice-new')}?customer={customer.pk}")
            return redirect("customers:detail", pk=customer.pk)
        return self._render(request, form)


class CustomerDetailView(ModulePermissionRequiredMixin, View):
    """The 360° profile."""

    permission_required = "customers.view_customer"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Profile page."""
        from messaging.forms import TimelineEntryForm
        from messaging.services import timeline

        customer = scoped_customer(request, pk)
        consents = [
            (label, services.consent_status(customer, channel))
            for channel, label in ConsentChannel.choices
        ]
        today = timezone.localdate()
        context = {
            "customer": customer,
            "travellers": customer.travellers.all(),
            **documents_context(request, customer),
            "timeline_page": timeline(customer, request.GET.get("page")),
            "consents": consents,
            "consent_form": ConsentForm(),
            "entry_form": TimelineEntryForm(),
            "opening_balance": (
                getattr(customer, "opening_balance", None)
                if hasattr(customer, "opening_balance")
                else None
            ),
            "leads": customer.leads.select_related("owner").order_by("-created_at")[:10],
            "conversations": customer.conversations.select_related("channel_account"),
            "follow_ups": customer.follow_ups.filter(status="PENDING").select_related(
                "assigned_to"
            )[:10],
            "sales_panel": sales_panel(customer, request.user),
            **customer_pane_context(request),
            "pane_customers": with_balances(request, filtered_customers(request)[:PAGE_SIZE]),
            "passport_warn_by": add_months(today, get_settings().passport_warning_months),
        }
        panel = context["sales_panel"]
        tab = request.GET.get("tab", "")
        if tab not in PROFILE_TABS or (tab == "bookings" and panel is None):
            tab = "bookings" if panel is not None else "timeline"
        self_traveller = next(
            (t for t in context["travellers"] if t.relation == "SELF" and t.passport_number), None
        )
        context.update(
            tab=tab,
            lifetime_sales=(
                sum((line.current_total for line in panel["lines"]), 0) if panel else None
            ),
            passport=self_traveller,
        )
        return render(request, "customers/profile.html", context)


class CustomerEditView(ModulePermissionRequiredMixin, View):
    """Edit details."""

    permission_required = "customers.change_customer"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Form."""
        customer = scoped_customer(request, pk)
        return render(
            request,
            "customers/customer_form.html",
            {"form": CustomerForm(instance=customer), "customer": customer},
        )

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Save (audited)."""
        customer = scoped_customer(request, pk)
        form = CustomerForm(request.POST, instance=customer)
        if form.is_valid():
            form.save()
            messages.success(request, _("Customer saved."))
            return redirect("customers:detail", pk=customer.pk)
        return render(request, "customers/customer_form.html", {"form": form, "customer": customer})


class TravellerView(ModulePermissionRequiredMixin, View):
    """Add (`/travellers/new/`) or edit (`/travellers/<id>/`) a traveller."""

    permission_required = "customers.change_customer"

    def _get(
        self, request: HttpRequest, pk: Any, traveller_id: int | None
    ) -> tuple[Customer, Traveller | None]:
        customer = scoped_customer(request, pk)
        traveller = (
            get_object_or_404(customer.travellers.all(), pk=traveller_id) if traveller_id else None
        )
        return customer, traveller

    def get(self, request: HttpRequest, pk: Any, traveller_id: int | None = None) -> HttpResponse:
        """Form."""
        customer, traveller = self._get(request, pk, traveller_id)
        return render(
            request,
            "customers/traveller_form.html",
            {"form": TravellerForm(instance=traveller), "customer": customer},
        )

    def post(self, request: HttpRequest, pk: Any, traveller_id: int | None = None) -> HttpResponse:
        """Save."""
        customer, traveller = self._get(request, pk, traveller_id)
        form = TravellerForm(request.POST, instance=traveller)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.customer = customer
            obj.save()
            messages.success(request, _("Traveller saved."))
            return redirect(f"{reverse('customers:detail', args=[customer.pk])}?tab=travellers")
        return render(
            request, "customers/traveller_form.html", {"form": form, "customer": customer}
        )


class DocumentUploadView(ModulePermissionRequiredMixin, View):
    """Upload to the vault."""

    permission_required = "customers.add_customerdocument"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Form."""
        customer = scoped_customer(request, pk)
        return render(
            request,
            "customers/document_upload.html",
            {
                "form": DocumentUploadForm(),
                "customer": customer,
                **upload_page_context(request, customer),
            },
        )

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Validate and store privately."""
        customer = scoped_customer(request, pk)
        form = DocumentUploadForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                services.add_document(
                    customer,
                    form.cleaned_data["file"],
                    form.cleaned_data["doc_type"],
                    by_user=request.user,
                    expiry_date=form.cleaned_data.get("expiry_date"),
                )
            except DomainError as err:
                form.add_error("file", err.message)
            else:
                messages.success(request, _("Document uploaded."))
                return redirect(f"{reverse('customers:detail', args=[customer.pk])}?tab=documents")
        return render(
            request,
            "customers/document_upload.html",
            {"form": form, "customer": customer, **upload_page_context(request, customer)},
        )


class DocumentEditView(ModulePermissionRequiredMixin, View):
    """Change a document's type or expiry date, or replace its file."""

    permission_required = "customers.change_customerdocument"

    def render_form(
        self, request: HttpRequest, customer: Customer, document: Any, form: Any
    ) -> HttpResponse:
        """The upload page in edit mode."""
        context = {"form": form, "customer": customer, "document": document}
        return render(
            request,
            "customers/document_upload.html",
            {**context, **upload_page_context(request, customer)},
        )

    def get(self, request: HttpRequest, pk: Any, doc_pk: Any) -> HttpResponse:
        """Form with the document's values."""
        customer = scoped_customer(request, pk)
        document = scoped_document(request, customer, doc_pk)
        return self.render_form(request, customer, document, DocumentEditForm(document=document))

    def post(self, request: HttpRequest, pk: Any, doc_pk: Any) -> HttpResponse:
        """Validate and save; the audit trail records what changed."""
        customer = scoped_customer(request, pk)
        document = scoped_document(request, customer, doc_pk)
        form = DocumentEditForm(request.POST, request.FILES, document=document)
        if form.is_valid():
            try:
                services.update_document(
                    document,
                    form.cleaned_data["doc_type"],
                    expiry_date=form.cleaned_data.get("expiry_date"),
                    file=form.cleaned_data.get("file"),
                )
            except DomainError as err:
                form.add_error("file", err.message)
            else:
                messages.success(request, _("Document saved."))
                return redirect(upload_page_url(customer))
        return self.render_form(request, customer, document, form)


class DocumentDeleteView(ModulePermissionRequiredMixin, View):
    """Take a document out of the vault (soft delete)."""

    permission_required = "customers.delete_customerdocument"

    def post(self, request: HttpRequest, pk: Any, doc_pk: Any) -> HttpResponse:
        """Delete and go back to the upload page."""
        customer = scoped_customer(request, pk)
        document = scoped_document(request, customer, doc_pk)
        services.delete_document(document, by_user=request.user)
        messages.success(request, _("Document deleted."))
        return redirect(upload_page_url(customer))


class DocumentFileView(ModulePermissionRequiredMixin, View):
    """Return a vault file (private storage; viewing is not audited)."""

    permission_required = "customers.view_customer"

    def get(self, request: HttpRequest, pk: Any, doc_pk: Any) -> FileResponse:
        """Identity documents need `view_identity_documents`."""
        customer = scoped_customer(request, pk)
        document = scoped_document(request, customer, doc_pk)
        if not request.user.has_perm(
            "customers.view_customerdocument"
        ) and not request.user.has_perm("customers.view_identity_documents"):
            raise Http404
        response = FileResponse(
            document.file.open("rb"), filename=document.original_name or "document"
        )
        response["Cache-Control"] = "private, no-store"
        return response


class ConsentView(ModulePermissionRequiredMixin, View):
    """Grant or withdraw consent per channel."""

    permission_required = "customers.change_customer"

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Record."""
        customer = scoped_customer(request, pk)
        form = ConsentForm(request.POST)
        if form.is_valid():
            services.record_consent(
                customer,
                form.cleaned_data["channel"],
                form.cleaned_data["status"],
                ConsentSource.FORM,
                request.user,
            )
            messages.success(request, _("Consent updated."))
        return redirect(f"{reverse('customers:detail', args=[customer.pk])}?tab=details")


def sales_panel(customer: Customer, user: Any) -> dict[str, Any] | None:
    """Bookings, balance and credit from sales (FR-023, FR-025, FR-026)."""
    if not user.has_perm("sales.view_invoice"):
        return None
    from sales import services as sales

    return {
        "balance": sales.customer_balance(customer),
        "credit": sales.customer_credit(customer),
        "invoices": sales.customer_invoice_summary(customer),
        "lines": list(services.service_history(customer, user)[:50]),
    }


class CustomerLedgerView(ModulePermissionRequiredMixin, View):
    """Full ledger, paginated, with running balance (research R18)."""

    permission_required = "customers.view_customer"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Ledger."""
        from sales import services as sales

        customer = scoped_customer(request, pk)
        page = sales.customer_ledger(customer, request.GET.get("page"))
        # The paginator holds every row, so the totals need no second pass over the ledger.
        totals = sales.ledger_totals(list(page.paginator.object_list))
        return render(
            request,
            "customers/ledger.html",
            {
                "customer": customer,
                "page_obj": page,
                "totals": totals,
                "balance": totals["balance"],
                "credit": sales.customer_credit(customer),
            },
        )


class RepeatServiceView(ModulePermissionRequiredMixin, View):
    """Customers who travelled with a service in a month (default: same month last year) — FR-029."""

    permission_required = "customers.view_customer"

    def get(self, request: HttpRequest) -> HttpResponse:
        """List."""
        import datetime as dt

        from core.constants import ServiceType

        today = timezone.localdate()
        service = request.GET.get("service") or ServiceType.HAJJ_UMRAH
        month_text = request.GET.get("month") or f"{today.year - 1}-{today.month:02d}"
        try:
            year, month = (int(x) for x in month_text.split("-")[:2])
            month_date = dt.date(year, month, 1)
        except (ValueError, TypeError):
            month_date = dt.date(today.year - 1, today.month, 1)
        rows = services.due_for_repeat(service, month_date, request.user)
        channel_labels = dict(ConsentChannel.choices)
        for row in rows:
            row["consents"] = [
                (channel_labels.get(channel, channel), status)
                for channel, status in row["consent"].items()
            ]
        return render(
            request,
            "customers/repeat.html",
            {
                "rows": rows,
                "service": service,
                "service_label": dict(ServiceType.choices).get(service, service),
                "month": month_date,
                "services": ServiceType.choices,
            },
        )
