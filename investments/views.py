"""Investors, profit distribution and loans (management) plus the read-only investor portal."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View

from audit.constants import AuditAction
from audit.services import history_for
from core.constants import PAGE_SIZE
from core.exceptions import DomainError
from core.mixins import ModulePermissionRequiredMixin
from core.money import ZERO
from investments import services
from investments.constants import RUN_TONE, InvestmentStatus, LoanDirection, LoanStatus, RunStatus
from investments.forms import DistributionForm, InvestmentForm, InvestorForm, LoanForm, PaidForm
from investments.models import DistributionRun, Investment, Investor, Loan, LoanInstalment


def _history(record: Any) -> list[dict[str, Any]]:
    """Audit entries shaped for `includes/history_timeline.html`, newest first.

    Only edits list their field changes; a create entry repeats the whole record (with raw ids),
    which the page above already shows.
    """
    entries = []
    for entry in history_for(record)[:30]:
        changes = ""
        if entry.action == AuditAction.UPDATE:
            changes = "; ".join(
                f"{field.replace('_', ' ').capitalize()}: {pair[0] or '—'} → {pair[1] or '—'}"
                for field, pair in (entry.changes or {}).items()
            )
        entries.append(
            {
                "at": entry.created_at,
                "title": entry.get_action_display(),
                "text": changes,
                "user": entry.actor or _("System"),
            }
        )
    return entries


# --------------------------------------------------------------------------- investors


class InvestorListView(ModulePermissionRequiredMixin, View):
    """Investors with capital and profit paid."""

    permission_required = "investments.view_investor"

    def get(self, request: HttpRequest) -> HttpResponse:
        """List."""
        query = request.GET.get("q", "").strip()
        investors = Investor.objects.annotate(
            capital=Sum(
                "investments__amount", filter=Q(investments__status=InvestmentStatus.ACTIVE)
            ),
            n=Count(
                "investments", filter=Q(investments__status=InvestmentStatus.ACTIVE), distinct=True
            ),
        ).select_related("user")
        everyone = investors
        if query:
            investors = investors.filter(Q(name__icontains=query) | Q(code__icontains=query))
        paid = dict(
            Investor.objects.filter(distributions__run__status=RunStatus.PAID)
            .values_list("pk")
            .annotate(t=Sum("distributions__amount"))
        )
        # Meta.ordering is dropped from a grouped query, so order again.
        page = Paginator(investors.order_by("name", "pk"), PAGE_SIZE).get_page(
            request.GET.get("page")
        )
        rows = [(i, paid.get(i.pk, ZERO)) for i in page.object_list]
        return render(
            request,
            "investments/investor_list.html",
            {
                "rows": rows,
                "page_obj": page,
                "query": query,
                "capital": sum((i.capital or ZERO for i in everyone if i.is_active), ZERO),
                "paid_total": sum(paid.values(), ZERO),
                "runs": DistributionRun.objects.all()[:4],
                "tones": RUN_TONE,
            },
        )


class InvestorFormView(ModulePermissionRequiredMixin, View):
    """Add or edit an investor."""

    permission_required = "investments.change_investor"

    def _get(self, pk: Any) -> Investor | None:
        return get_object_or_404(Investor, pk=pk) if pk else None

    def get(self, request: HttpRequest, pk: Any = None) -> HttpResponse:
        """Form."""
        investor = self._get(pk)
        return render(
            request,
            "investments/investor_form.html",
            {"form": InvestorForm(instance=investor), "investor": investor},
        )

    def post(self, request: HttpRequest, pk: Any = None) -> HttpResponse:
        """Save."""
        investor = self._get(pk)
        if investor is None and not request.user.has_perm("investments.add_investor"):
            raise Http404
        form = InvestorForm(request.POST, instance=investor)
        if form.is_valid():
            try:
                if investor is None:
                    investor = services.create_investor(form.cleaned_data, request.user)
                else:
                    services.update_investor(investor, form.cleaned_data)
            except DomainError as err:
                form.add_error("user", err.message)
            else:
                messages.success(request, _("Investor saved."))
                return redirect("investments:investor-detail", pk=investor.pk)
        return render(
            request, "investments/investor_form.html", {"form": form, "investor": investor}
        )


class InvestorDetailView(ModulePermissionRequiredMixin, View):
    """Investments, profit shares and statements of one investor."""

    permission_required = "investments.view_investor"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Render."""
        investor = get_object_or_404(Investor.objects.select_related("user"), pk=pk)
        overview = services.investor_overview(investor)
        g = request.GET
        return render(
            request,
            "investments/investor_detail.html",
            {
                "investor": investor,
                "overview": overview,
                # Investments and profit shares page on their own, ten rows each.
                "investments_page": Paginator(overview.investments, PAGE_SIZE).get_page(
                    g.get("inv_page")
                ),
                "shares_page": Paginator(overview.shares, PAGE_SIZE).get_page(g.get("shares_page")),
                "history": _history(investor),
                "form": InvestmentForm(),
                "add_open": request.GET.get("add") == "1",
                "tones": RUN_TONE,
                "today": timezone.localdate(),
            },
        )


class InvestmentActionView(ModulePermissionRequiredMixin, View):
    """Add an investment or withdraw one."""

    permission_required = "investments.add_investment"

    def post(self, request: HttpRequest, pk: Any, action: str) -> HttpResponse:
        """Run."""
        investor = get_object_or_404(Investor, pk=pk)
        try:
            if action == "add":
                form = InvestmentForm(request.POST)
                if not form.is_valid():
                    raise DomainError("INVALID", _("Check the date, amount and profit share."))
                services.add_investment(investor, form.cleaned_data, request.user)
                messages.success(request, _("Investment recorded."))
            elif action == "withdraw":
                if not request.user.has_perm("investments.change_investment"):
                    raise Http404
                investment = get_object_or_404(
                    Investment, pk=request.POST.get("investment"), investor=investor
                )
                services.withdraw_investment(investment, timezone.localdate())
                messages.success(request, _("Investment marked withdrawn."))
            else:
                raise Http404
        except DomainError as err:
            messages.error(request, err.message)
        return redirect("investments:investor-detail", pk=investor.pk)


# --------------------------------------------------------------------------- distribution


class DistributionListView(ModulePermissionRequiredMixin, View):
    """Runs and the form to prepare the next one (default: last finished quarter)."""

    permission_required = "investments.view_distributionrun"

    def get(self, request: HttpRequest) -> HttpResponse:
        """List."""
        start, end, label = services.previous_quarter()
        runs = DistributionRun.objects.annotate(distributed=Sum("distributions__amount"))
        # Meta.ordering is dropped from a grouped query, so order again.
        page = Paginator(runs.order_by("-period_end", "pk"), PAGE_SIZE).get_page(
            request.GET.get("page")
        )
        return render(
            request,
            "investments/distribution_list.html",
            {
                "runs": page.object_list,
                "page_obj": page,
                "form": DistributionForm(
                    initial={"period_start": start, "period_end": end, "label": label}
                ),
                "tones": RUN_TONE,
            },
        )

    def post(self, request: HttpRequest) -> HttpResponse:
        """Prepare or recalculate."""
        if not request.user.has_perm("investments.add_distributionrun"):
            raise Http404
        form = DistributionForm(request.POST)
        if not form.is_valid():
            messages.error(request, _("Enter the period and a name."))
            return redirect("investments:distribution-list")
        d = form.cleaned_data
        try:
            run = services.prepare_distribution(
                d["period_start"], d["period_end"], d["label"], request.user
            )
        except DomainError as err:
            messages.error(request, err.message)
            return redirect("investments:distribution-list")
        messages.success(request, _("%(run)s calculated from the profit & loss.") % {"run": run})
        return redirect("investments:distribution-detail", pk=run.pk)


class DistributionDetailView(ModulePermissionRequiredMixin, View):
    """Shares of a run; recalculate, approve, mark paid."""

    permission_required = "investments.view_distributionrun"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Render."""
        run = get_object_or_404(
            DistributionRun.objects.select_related("paid_from", "approved_by", "created_by"), pk=pk
        )
        return render(
            request,
            "investments/distribution_detail.html",
            {
                "run": run,
                "history": _history(run),
                "rows_page": Paginator(
                    run.distributions.select_related("investor", "investment"), PAGE_SIZE
                ).get_page(request.GET.get("page")),
                "total": run.total(),
                "paid_form": PaidForm(),
                "tones": RUN_TONE,
            },
        )

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """`action` = recalculate | approve | paid."""
        run = get_object_or_404(DistributionRun, pk=pk)
        action = request.POST.get("action")
        if not request.user.has_perm("investments.change_distributionrun"):
            raise Http404
        try:
            if action == "recalculate":
                services.prepare_distribution(
                    run.period_start, run.period_end, run.label, request.user
                )
                messages.success(request, _("Recalculated."))
            elif action == "approve":
                services.approve_distribution(run, request.user)
                messages.success(request, _("Approved. Investors can now see their statement."))
            elif action == "paid":
                form = PaidForm(request.POST)
                if not form.is_valid():
                    raise DomainError("INVALID", _("Enter the payment date and account."))
                services.mark_distribution_paid(
                    run, form.cleaned_data["account"], form.cleaned_data["paid_on"], request.user
                )
                messages.success(request, _("Marked paid."))
            else:
                raise Http404
        except DomainError as err:
            messages.error(request, err.message)
        return redirect("investments:distribution-detail", pk=run.pk)


def _statement(
    request: HttpRequest,
    investor: Investor,
    run: DistributionRun,
    back_url: str,
    back_label: str,
    investor_copy: bool = False,
) -> HttpResponse:
    """Render one investor's statement; the investor's own copy also gets the private-link note."""
    rows = run.distributions.filter(investor=investor).select_related("investment")
    if not rows.exists():
        raise Http404
    return render(
        request,
        "investments/statement.html",
        {
            "investor": investor,
            "run": run,
            "rows": rows,
            "total": rows.aggregate(t=Sum("amount"))["t"] or ZERO,
            "back_url": back_url,
            "back_label": back_label,
            "investor_copy": investor_copy,
        },
    )


class StatementView(ModulePermissionRequiredMixin, View):
    """An investor's statement for one run (staff view)."""

    permission_required = "investments.view_investor"

    def get(self, request: HttpRequest, pk: Any, run: Any) -> HttpResponse:
        """Render the printable statement."""
        investor = get_object_or_404(Investor, pk=pk)
        return _statement(
            request,
            investor,
            get_object_or_404(DistributionRun, pk=run),
            reverse("investments:investor-detail", args=[investor.pk]),
            _("Back to investor"),
        )


# --------------------------------------------------------------------------- loans


class LoanListView(ModulePermissionRequiredMixin, View):
    """Loans taken and given with outstanding balances and the next instalment."""

    permission_required = "investments.view_loan"

    def get(self, request: HttpRequest) -> HttpResponse:
        """List."""
        direction = request.GET.get("direction", "")
        status = request.GET.get("status", LoanStatus.ACTIVE)
        query = request.GET.get("q", "").strip()
        loans = Loan.objects.select_related("account")
        if query:
            loans = loans.filter(Q(counterparty__icontains=query) | Q(number__icontains=query))
        if direction in LoanDirection.values:
            loans = loans.filter(direction=direction)
        if status:
            loans = loans.filter(status=status)
        page = Paginator(services.with_balances(loans), PAGE_SIZE).get_page(request.GET.get("page"))
        rows = services.balance_rows(page.object_list)
        active = services.loan_rows(Loan.objects.filter(status=LoanStatus.ACTIVE))
        owed = sum((r.outstanding for r in active if r.loan.direction == LoanDirection.TAKEN), ZERO)
        due = sum((r.outstanding for r in active if r.loan.direction == LoanDirection.GIVEN), ZERO)
        overdue = LoanInstalment.objects.filter(
            paid_on__isnull=True, loan__status=LoanStatus.ACTIVE, due_date__lt=timezone.localdate()
        ).count()
        return render(
            request,
            "investments/loan_list.html",
            {
                "rows": rows,
                "page_obj": page,
                "direction": direction,
                "status": status,
                "query": query,
                "filtered": bool(query or direction or status != LoanStatus.ACTIVE),
                "owed": owed,
                "receivable": due,
                "overdue": overdue,
                "today": timezone.localdate(),
            },
        )


class LoanCreateView(ModulePermissionRequiredMixin, View):
    """New loan."""

    permission_required = "investments.add_loan"

    def get(self, request: HttpRequest) -> HttpResponse:
        """Form."""
        return render(request, "investments/loan_form.html", {"form": LoanForm()})

    def post(self, request: HttpRequest) -> HttpResponse:
        """Save and show the schedule."""
        form = LoanForm(request.POST)
        if form.is_valid():
            try:
                loan = services.create_loan(form.cleaned_data, request.user)
            except DomainError as err:
                form.add_error(None, err.message)
            else:
                messages.success(
                    request, _("Loan %(n)s recorded with its schedule.") % {"n": loan.number}
                )
                return redirect("investments:loan-detail", pk=loan.pk)
        return render(request, "investments/loan_form.html", {"form": form})


class LoanDetailView(ModulePermissionRequiredMixin, View):
    """Schedule, balance and recording the next instalment."""

    permission_required = "investments.view_loan"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Render."""
        loan = get_object_or_404(Loan.objects.select_related("account", "created_by"), pk=pk)
        schedule = list(loan.schedule.select_related("paid_account", "interest_expense"))
        nxt = services.next_due(loan)
        # Ten instalments a page; with no page asked for, open the page that holds the next due.
        page_no = request.GET.get("page")
        if page_no is None and nxt is not None:
            index = next((n for n, i in enumerate(schedule) if i.pk == nxt.pk), 0)
            page_no = str(index // PAGE_SIZE + 1)
        schedule_page = Paginator(schedule, PAGE_SIZE).get_page(page_no)
        return render(
            request,
            "investments/loan_detail.html",
            {
                "loan": loan,
                "history": _history(loan),
                "schedule": schedule,
                "schedule_page": schedule_page,
                "outstanding": services.outstanding(loan),
                "next": nxt,
                "overdue": bool(nxt and nxt.due_date < timezone.localdate()),
                "paid_interest": sum((i.interest_part for i in schedule if i.is_paid), ZERO),
                "form": PaidForm(
                    initial={"paid_on": timezone.localdate(), "account": loan.account_id}
                ),
                "today": timezone.localdate(),
            },
        )

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Record the next instalment."""
        if not request.user.has_perm("investments.change_loaninstalment"):
            raise Http404
        loan = get_object_or_404(Loan, pk=pk)
        instalment = get_object_or_404(LoanInstalment, pk=request.POST.get("instalment"), loan=loan)
        form = PaidForm(request.POST)
        try:
            if not form.is_valid():
                raise DomainError("INVALID", _("Enter the date and account."))
            d = form.cleaned_data
            services.record_instalment(
                instalment, d["paid_on"], d["account"], d["reference"], request.user
            )
        except DomainError as err:
            messages.error(request, err.message)
        else:
            messages.success(request, _("Instalment #%(n)s recorded.") % {"n": instalment.number})
        return redirect("investments:loan-detail", pk=loan.pk)


# --------------------------------------------------------------------------- investor portal (read only)


def _own_investor(request: HttpRequest) -> Investor:
    investor = Investor.objects.filter(user=request.user, is_active=True).first()
    if investor is None:
        raise Http404
    return investor


class PortalView(LoginRequiredMixin, View):
    """The investor's own page: investments, profit payments and statements. Nothing can be changed."""

    def get(self, request: HttpRequest) -> HttpResponse:
        """Render."""
        investor = _own_investor(request)
        summary = services.portal_summary(investor)
        years = sorted({run.period_end.year for run, _a in summary.quarters})
        year = request.GET.get("year", "all")
        shown = [
            (run, amount)
            for run, amount in summary.quarters
            if year == "all" or str(run.period_end.year) == year
        ]
        top = max((a for _r, a in shown), default=ZERO) or 1
        bars = [
            {
                "run": run,
                "amount": amount,
                "step": max(1, round(amount * 10 / top)) if amount > 0 else 0,
                "top": amount == top and amount > 0,
            }
            for run, amount in shown
        ]
        return render(
            request,
            "investments/portal.html",
            {
                "s": summary,
                "bars": bars,
                "years": years,
                "year": year,
                "year_total": sum((a for _r, a in shown), ZERO),
                "statements": [run for run, _a in reversed(summary.quarters)],
            },
        )


class PortalStatementView(LoginRequiredMixin, View):
    """Own statement for a published run (printable / save as PDF)."""

    def get(self, request: HttpRequest, run: Any) -> HttpResponse:
        """Render."""
        investor = _own_investor(request)
        published = get_object_or_404(
            DistributionRun, pk=run, status__in=[RunStatus.APPROVED, RunStatus.PAID]
        )
        return _statement(
            request,
            investor,
            published,
            reverse("investments:portal"),
            _("Back to your portal"),
            investor_copy=True,
        )
