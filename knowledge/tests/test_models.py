"""Knowledge articles: queryset used by the AI later, expiry, soft delete, audit."""

import datetime as dt

import pytest
import time_machine
from django.db import IntegrityError, transaction

from audit.services import history_for
from core.constants import ServiceType
from core.models import Country
from knowledge.constants import ArticleKind, ArticleStatus
from knowledge.models import KnowledgeArticle
from knowledge.tests.factories import KnowledgeArticleFactory

pytestmark = pytest.mark.django_db
TODAY = dt.date(2026, 12, 8)


@time_machine.travel("2026-12-08 10:00 +0600", tick=False)
def test_current_is_published_and_still_valid():
    keep_open = KnowledgeArticleFactory(valid_until=None)
    keep_today = KnowledgeArticleFactory(valid_until=TODAY)
    KnowledgeArticleFactory(valid_until=TODAY - dt.timedelta(days=1))
    KnowledgeArticleFactory(status=ArticleStatus.DRAFT)
    gone = KnowledgeArticleFactory()
    gone.soft_delete()
    assert set(KnowledgeArticle.objects.current()) == {keep_open, keep_today}
    assert set(KnowledgeArticle.objects.current(TODAY + dt.timedelta(days=1))) == {keep_open}


def test_published_and_search():
    visa = KnowledgeArticleFactory(title="Saudi visit visa", body="Bring a photo.")
    fee = KnowledgeArticleFactory(title="Bank charges", body="Visa card fee is 2%.")
    KnowledgeArticleFactory(title="Draft", status=ArticleStatus.DRAFT)
    assert KnowledgeArticle.objects.published().count() == 2
    assert set(KnowledgeArticle.objects.search("visa")) == {visa, fee}
    assert set(KnowledgeArticle.objects.search("  ")) == set(KnowledgeArticle.objects.all())


def test_for_reader_hides_drafts_without_change_permission(make_user):
    published = KnowledgeArticleFactory()
    draft = KnowledgeArticleFactory(status=ArticleStatus.DRAFT)
    reader = make_user(perms=["knowledge.view_knowledgearticle"])
    editor = make_user(
        perms=["knowledge.view_knowledgearticle", "knowledge.change_knowledgearticle"]
    )
    assert list(KnowledgeArticle.objects.for_reader(reader)) == [published]
    assert set(KnowledgeArticle.objects.for_reader(editor)) == {published, draft}


@time_machine.travel("2026-12-08 10:00 +0600", tick=False)
def test_is_expired_and_str():
    article = KnowledgeArticleFactory(title="Umrah fees", valid_until=TODAY)
    assert str(article) == "Umrah fees"
    assert not article.is_expired
    article.valid_until = TODAY - dt.timedelta(days=1)
    assert article.is_expired
    article.valid_until = None
    assert not article.is_expired


def test_countries_link_and_filters():
    sa = Country.objects.get(code="SA")
    article = KnowledgeArticleFactory(kind=ArticleKind.VISA_RULE, service_type=ServiceType.VISA)
    article.countries.set([sa])
    assert list(sa.knowledge_articles.all()) == [article]


def test_soft_delete_and_audit(make_user):
    user = make_user()
    article = KnowledgeArticleFactory()
    article.soft_delete(by_user=user)
    assert not KnowledgeArticle.objects.filter(pk=article.pk).exists()
    assert KnowledgeArticle.all_objects.filter(pk=article.pk).exists()
    assert {e.action for e in history_for(article)} >= {"CREATE", "DELETE"}


def test_status_is_checked_in_the_database():
    with pytest.raises(IntegrityError), transaction.atomic():
        KnowledgeArticleFactory(status="OLD")
