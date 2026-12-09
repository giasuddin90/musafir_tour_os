"""Knowledge base pages: list with search and filters, detail, create, edit, delete."""

import pytest

from core.constants import ServiceType
from core.models import Country
from knowledge.constants import ArticleKind, ArticleStatus, Language
from knowledge.models import KnowledgeArticle
from knowledge.tests.factories import KnowledgeArticleFactory

pytestmark = pytest.mark.django_db
VIEW = "knowledge.view_knowledgearticle"
EDIT = [
    VIEW,
    "knowledge.add_knowledgearticle",
    "knowledge.change_knowledgearticle",
    "knowledge.delete_knowledgearticle",
]


@pytest.fixture
def reader(make_user):
    return make_user(perms=[VIEW])


@pytest.fixture
def editor(make_user):
    return make_user(perms=EDIT, name="Editor")


def test_no_permission_is_404(client, make_user):
    article = KnowledgeArticleFactory()
    client.force_login(make_user())
    for url in [
        "/knowledge/",
        "/knowledge/new/",
        f"/knowledge/{article.pk}/",
        f"/knowledge/{article.pk}/edit/",
    ]:
        assert client.get(url).status_code == 404, url
    assert client.post(f"/knowledge/{article.pk}/delete/").status_code == 404


def test_signed_out_is_sent_to_sign_in(client):
    assert client.get("/knowledge/").status_code == 302


def test_reader_sees_published_only(client, reader):
    KnowledgeArticleFactory(title="Hajj package rules")
    draft = KnowledgeArticleFactory(title="Secret draft", status=ArticleStatus.DRAFT)
    client.force_login(reader)
    response = client.get("/knowledge/")
    assert response.status_code == 200
    assert "knowledge/article_list.html" in [t.name for t in response.templates]
    page = response.content.decode()
    assert "Hajj package rules" in page and "Secret draft" not in page
    assert "/knowledge/new/" not in page
    assert client.get(f"/knowledge/{draft.pk}/").status_code == 404
    assert client.get("/knowledge/new/").status_code == 404


def test_list_search_and_filters(client, editor):
    sa = Country.objects.get(code="SA")
    umrah = KnowledgeArticleFactory(
        title="Umrah visa",
        kind=ArticleKind.VISA_RULE,
        service_type=ServiceType.HAJJ_UMRAH,
        language=Language.BN,
    )
    umrah.countries.set([sa])
    KnowledgeArticleFactory(title="Refund policy", kind=ArticleKind.POLICY)
    KnowledgeArticleFactory(title="Old draft", status=ArticleStatus.DRAFT)
    client.force_login(editor)

    def titles(query):
        return client.get(f"/knowledge/?{query}").content.decode()

    assert "Old draft" in titles("")
    for query in [
        "q=umrah",
        "kind=VISA_RULE",
        "service=HAJJ_UMRAH",
        f"country={sa.pk}",
        "language=BN",
    ]:
        page = titles(query)
        assert "Umrah visa" in page and "Refund policy" not in page, query
    page = titles("status=DRAFT")
    assert "Old draft" in page and "Umrah visa" not in page
    assert "Umrah visa" in titles("country=abc")


def test_list_is_paginated(client, reader):
    from core.constants import PAGE_SIZE

    KnowledgeArticleFactory.create_batch(PAGE_SIZE + 1)
    client.force_login(reader)
    assert len(client.get("/knowledge/").context["page_obj"].object_list) == PAGE_SIZE


def test_detail_shows_body_and_history(client, reader):
    article = KnowledgeArticleFactory(title="Bank fee", body="Line one\nLine <b>two</b>")
    client.force_login(reader)
    response = client.get(f"/knowledge/{article.pk}/")
    assert response.status_code == 200
    assert "knowledge/article_detail.html" in [t.name for t in response.templates]
    page = response.content.decode()
    assert "Line one<br>Line &lt;b&gt;two&lt;/b&gt;" in page
    assert "Created" in page
    assert f"/knowledge/{article.pk}/edit/" not in page


def test_create_edit_and_delete(client, editor):
    sa = Country.objects.get(code="SA")
    client.force_login(editor)
    response = client.get("/knowledge/new/")
    assert response.status_code == 200
    assert "knowledge/article_form.html" in [t.name for t in response.templates]
    assert response.context["form"].initial["owner"] == editor.pk
    data = {
        "title": "Saudi Umrah visa",
        "kind": ArticleKind.VISA_RULE,
        "service_type": ServiceType.HAJJ_UMRAH,
        "countries": [sa.pk],
        "language": Language.EN,
        "status": ArticleStatus.PUBLISHED,
        "valid_until": "2027-06-30",
        "owner": editor.pk,
        "body": "Passport valid 6 months.",
    }
    response = client.post("/knowledge/new/", data)
    article = KnowledgeArticle.objects.get(title="Saudi Umrah visa")
    assert response.status_code == 302 and response.url == f"/knowledge/{article.pk}/"
    assert list(article.countries.all()) == [sa]

    assert client.get(f"/knowledge/{article.pk}/edit/").status_code == 200
    response = client.post(f"/knowledge/{article.pk}/edit/", {**data, "title": "Umrah visa"})
    assert response.status_code == 302
    article.refresh_from_db()
    assert article.title == "Umrah visa"

    assert client.get(f"/knowledge/{article.pk}/delete/").status_code == 405
    response = client.post(f"/knowledge/{article.pk}/delete/")
    assert response.status_code == 302 and response.url == "/knowledge/"
    assert not KnowledgeArticle.objects.filter(pk=article.pk).exists()
    assert client.get(f"/knowledge/{article.pk}/").status_code == 404


def test_invalid_form_shows_errors(client, editor):
    client.force_login(editor)
    response = client.post("/knowledge/new/", {"title": ""})
    assert response.status_code == 200
    assert response.context["form"].errors["title"]
    article = KnowledgeArticleFactory()
    response = client.post(f"/knowledge/{article.pk}/edit/", {"title": ""})
    assert response.status_code == 200 and response.context["article"] == article


def test_menu_shows_knowledge_base(client, reader):
    client.force_login(reader)
    assert 'href="/knowledge/"' in client.get("/knowledge/").content.decode()
