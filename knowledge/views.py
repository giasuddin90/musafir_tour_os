"""Knowledge base pages: list with search and filters, detail, create, edit and delete."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views import View

from audit.services import history_for
from core.constants import PAGE_SIZE, ServiceType
from core.filters import filter_chips
from core.mixins import ModulePermissionRequiredMixin
from core.models import Country
from knowledge.constants import ArticleKind, ArticleStatus, Language
from knowledge.forms import KnowledgeArticleForm
from knowledge.models import KnowledgeArticle, KnowledgeArticleQuerySet

# Simple filters: query parameter → (model field, allowed values).
FILTERS = {
    "kind": ("kind", ArticleKind.values),
    "service": ("service_type", ServiceType.values),
    "language": ("language", Language.values),
    "status": ("status", ArticleStatus.values),
}
HISTORY_TITLES = {
    "CREATE": gettext_lazy("Created"),
    "UPDATE": gettext_lazy("Edited"),
    "DELETE": gettext_lazy("Deleted"),
    "RESTORE": gettext_lazy("Restored"),
}


def _filtered(request: HttpRequest, skip: str = "") -> KnowledgeArticleQuerySet:
    """The articles the user may read, narrowed by the list's search and filters (bar `skip`)."""
    qs = KnowledgeArticle.objects.for_reader(request.user).search(request.GET.get("q", ""))
    for param, (field, allowed) in FILTERS.items():
        value = request.GET.get(param, "")
        if param != skip and value in allowed:
            qs = qs.filter(**{field: value})
    country = request.GET.get("country", "")
    if country.isdigit():
        qs = qs.filter(countries=int(country))
    return qs


def _filter_labels(request: HttpRequest, countries: list[Country]) -> list[tuple[str, str]]:
    """(label, query parameter) for each list filter in use, shown as removable chips.

    The type is left out: the type tabs already show it.
    """
    params = request.GET
    choices = {
        "service": dict(ServiceType.choices),
        "language": dict(Language.choices),
        "status": dict(ArticleStatus.choices),
    }
    labels = [
        (str(choices[key][params[key]]), key) for key in choices if params.get(key) in choices[key]
    ]
    country = params.get("country", "")
    if country.isdigit():
        name = next((c.name for c in countries if c.pk == int(country)), None)
        if name:
            labels.append((name, "country"))
    text = params.get("q", "").strip()
    if text:
        labels.append((f"“{text}”", "q"))
    return labels


class ArticleListView(ModulePermissionRequiredMixin, View):
    """Search and filter the knowledge base."""

    permission_required = "knowledge.view_knowledgearticle"

    def get(self, request: HttpRequest) -> HttpResponse:
        """List."""
        qs = _filtered(request).select_related("owner").prefetch_related("countries")
        page = Paginator(qs.distinct(), PAGE_SIZE).get_page(request.GET.get("page"))
        countries = list(
            Country.objects.active().filter(knowledge_articles__isnull=False).distinct()
        )
        # Type tab counts: every other filter applies, so each tab says what clicking it shows.
        kind_counts = {
            row["kind"]: row["n"]
            for row in _filtered(request, skip="kind")
            .values("kind")
            .annotate(n=Count("pk", distinct=True))
            .order_by()
        }
        labels = _filter_labels(request, countries)
        context = {
            "page_obj": page,
            "kinds": ArticleKind.choices,
            "kind": (
                request.GET.get("kind", "") if request.GET.get("kind") in ArticleKind.values else ""
            ),
            "kind_counts": kind_counts,
            "kind_total": sum(kind_counts.values()),
            "services": ServiceType.choices,
            "languages": Language.choices,
            "statuses": ArticleStatus.choices,
            "countries": countries,
            "active_filters": filter_chips(request, labels),
            "more_filters": sum(1 for _label, key in labels if key != "q"),
            "can_edit": request.user.has_perm("knowledge.change_knowledgearticle"),
        }
        return render(request, "knowledge/article_list.html", context)


class ArticleDetailView(ModulePermissionRequiredMixin, View):
    """One article with its change history."""

    permission_required = "knowledge.view_knowledgearticle"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Article page."""
        article = get_object_or_404(
            KnowledgeArticle.objects.for_reader(request.user).select_related("owner"), pk=pk
        )
        history = [
            {
                "at": entry.created_at,
                "title": HISTORY_TITLES.get(entry.action, entry.get_action_display()),
                "user": entry.actor,
            }
            for entry in history_for(article)
        ]
        context = {"article": article, "countries": article.countries.all(), "history": history}
        return render(request, "knowledge/article_detail.html", context)


class ArticleCreateView(ModulePermissionRequiredMixin, View):
    """New article; the author is the owner unless they pick someone else."""

    permission_required = "knowledge.add_knowledgearticle"

    def get(self, request: HttpRequest) -> HttpResponse:
        """Form."""
        form = KnowledgeArticleForm(initial={"owner": request.user.pk})
        return render(request, "knowledge/article_form.html", {"form": form})

    def post(self, request: HttpRequest) -> HttpResponse:
        """Save."""
        form = KnowledgeArticleForm(request.POST)
        if form.is_valid():
            article = form.save()
            messages.success(request, _("Article saved."))
            return redirect("knowledge:detail", pk=article.pk)
        return render(request, "knowledge/article_form.html", {"form": form})


class ArticleEditView(ModulePermissionRequiredMixin, View):
    """Edit an article."""

    permission_required = "knowledge.change_knowledgearticle"

    def get(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Form."""
        article = get_object_or_404(KnowledgeArticle, pk=pk)
        form = KnowledgeArticleForm(instance=article)
        return render(request, "knowledge/article_form.html", {"form": form, "article": article})

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Save."""
        article = get_object_or_404(KnowledgeArticle, pk=pk)
        form = KnowledgeArticleForm(request.POST, instance=article)
        if form.is_valid():
            form.save()
            messages.success(request, _("Article saved."))
            return redirect("knowledge:detail", pk=article.pk)
        return render(request, "knowledge/article_form.html", {"form": form, "article": article})


class ArticleDeleteView(ModulePermissionRequiredMixin, View):
    """Soft-delete an article (POST only)."""

    permission_required = "knowledge.delete_knowledgearticle"
    http_method_names = ["post"]

    def post(self, request: HttpRequest, pk: Any) -> HttpResponse:
        """Hide the article; the audit trail keeps it."""
        article = get_object_or_404(KnowledgeArticle, pk=pk)
        article.soft_delete(by_user=request.user)
        messages.success(request, _("Article deleted."))
        return redirect("knowledge:list")
