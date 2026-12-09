"""Knowledge base articles."""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from audit.mixins import AuditedModel
from core.constants import ServiceType
from core.models import SoftDeleteModel, UUIDModel
from core.querysets import SoftDeleteManager, SoftDeleteQuerySet
from knowledge.constants import ArticleKind, ArticleStatus, Language


class KnowledgeArticleQuerySet(SoftDeleteQuerySet):
    """Articles are company-wide (no data level); drafts are for editors only."""

    def published(self) -> KnowledgeArticleQuerySet:
        """Published articles, whether or not they are still valid."""
        return self.filter(status=ArticleStatus.PUBLISHED)

    def current(self, on: dt.date | None = None) -> KnowledgeArticleQuerySet:
        """Published articles still valid on `on` (today in Dhaka): the only ones answers use."""
        on = on or timezone.localdate()
        return self.published().filter(Q(valid_until__isnull=True) | Q(valid_until__gte=on))

    def search(self, text: str) -> KnowledgeArticleQuerySet:
        """Articles whose title or body contains `text` (case ignored); blank text matches all."""
        text = (text or "").strip()
        if not text:
            return self
        return self.filter(Q(title__icontains=text) | Q(body__icontains=text))

    def for_reader(self, user: Any) -> KnowledgeArticleQuerySet:
        """What `user` may open: everything for editors, published articles for everyone else."""
        if user.has_perm("knowledge.change_knowledgearticle"):
            return self
        return self.published()


_Manager = SoftDeleteManager.from_queryset(KnowledgeArticleQuerySet)


class KnowledgeArticle(UUIDModel, SoftDeleteModel, AuditedModel):
    """One controlled answer: a visa rule, package, fee, FAQ or policy."""

    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=20, choices=ArticleKind.choices)
    service_type = models.CharField(max_length=20, choices=ServiceType.choices, blank=True)
    countries = models.ManyToManyField(
        "core.Country", blank=True, related_name="knowledge_articles"
    )
    language = models.CharField(max_length=2, choices=Language.choices, default=Language.EN)
    status = models.CharField(
        max_length=10, choices=ArticleStatus.choices, default=ArticleStatus.DRAFT
    )
    # Null means the article does not expire.
    valid_until = models.DateField(null=True, blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="knowledge_articles",
    )
    body = models.TextField()

    objects = _Manager()  # type: ignore[misc,assignment]
    all_objects = _Manager(include_deleted=True)  # type: ignore[misc,assignment]

    class Meta:
        ordering = ["title"]
        indexes = [
            models.Index(fields=["status", "valid_until"], name="knowledge_status_valid_idx"),
            models.Index(fields=["kind", "service_type"], name="knowledge_kind_service_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=ArticleStatus.values), name="knowledge_article_status_valid"
            ),
            models.CheckConstraint(
                condition=Q(kind__in=ArticleKind.values), name="knowledge_article_kind_valid"
            ),
            models.CheckConstraint(
                condition=Q(language__in=Language.values),
                name="knowledge_article_language_valid",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    @property
    def is_expired(self) -> bool:
        """True once the valid-until date has passed."""
        return self.valid_until is not None and self.valid_until < timezone.localdate()
