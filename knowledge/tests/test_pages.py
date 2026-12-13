"""Knowledge base page layout: reading view states and list helpers."""

import datetime as dt

import pytest
import time_machine

from knowledge.constants import ArticleStatus
from knowledge.tests.factories import KnowledgeArticleFactory

pytestmark = pytest.mark.django_db
VIEW = "knowledge.view_knowledgearticle"
EDIT = [
    VIEW,
    "knowledge.add_knowledgearticle",
    "knowledge.change_knowledgearticle",
    "knowledge.delete_knowledgearticle",
]


@time_machine.travel(dt.datetime(2026, 12, 10, 6, 0, tzinfo=dt.timezone.utc))
def test_detail_body_in_paragraphs_with_back_link(client, make_user):
    article = KnowledgeArticleFactory(body="First para.\n\nSecond <i>para</i>.")
    client.force_login(make_user(perms=[VIEW]))
    page = client.get(f"/knowledge/{article.pk}/").content.decode()
    assert "<p>First para.</p>" in page
    assert "<p>Second &lt;i&gt;para&lt;/i&gt;.</p>" in page
    assert 'href="/knowledge/"' in page
    assert "Updated" in page and "10 Dec 2026" in page
    assert "Delete article" not in page


@time_machine.travel(dt.datetime(2026, 12, 10, 6, 0, tzinfo=dt.timezone.utc))
def test_detail_warns_when_expired(client, make_user):
    article = KnowledgeArticleFactory(valid_until=dt.date(2026, 12, 1))
    client.force_login(make_user(perms=[VIEW]))
    page = client.get(f"/knowledge/{article.pk}/").content.decode()
    assert "This article expired on 1 Dec 2026." in page


def test_detail_explains_draft_and_confirms_delete(client, make_user):
    article = KnowledgeArticleFactory(status=ArticleStatus.DRAFT, title="Hajj fees")
    client.force_login(make_user(perms=EDIT))
    page = client.get(f"/knowledge/{article.pk}/").content.decode()
    assert "Only editors can see this draft." in page
    assert "kb-danger" in page and "Delete article" in page
    assert "Hajj fees" in page


def test_list_type_tabs_count_within_other_filters(client, make_user):
    KnowledgeArticleFactory(kind="VISA_RULE", language="EN")
    KnowledgeArticleFactory(kind="VISA_RULE", language="BN")
    KnowledgeArticleFactory(kind="FEE", language="EN")
    client.force_login(make_user(perms=[VIEW]))
    response = client.get("/knowledge/?kind=FEE&language=EN")
    assert response.context["kind_counts"] == {"VISA_RULE": 1, "FEE": 1}
    assert response.context["kind_total"] == 2
    assert [a.kind for a in response.context["page_obj"]] == ["FEE"]


def test_list_filter_chips_and_range(client, make_user):
    KnowledgeArticleFactory(title="Umrah visa", service_type="HAJJ_UMRAH")
    client.force_login(make_user(perms=[VIEW]))
    response = client.get("/knowledge/?service=HAJJ_UMRAH&q=visa&kind=FAQ")
    labels = [label for label, _url in response.context["active_filters"]]
    assert labels == ["Hajj / Umrah", "“visa”"]
    response = client.get("/knowledge/?service=HAJJ_UMRAH")
    page = response.content.decode()
    assert "Showing 1–1 of 1" in page
    assert "?q=" not in dict(response.context["active_filters"]).get("Hajj / Umrah", "")


def test_list_empty_states(client, make_user):
    client.force_login(make_user(perms=[VIEW]))
    page = client.get("/knowledge/").content.decode()
    assert "No articles yet." in page
    KnowledgeArticleFactory(title="Hajj fee")
    page = client.get("/knowledge/?q=zzz").content.decode()
    assert "No articles match these filters." in page
    assert "No articles yet." not in page


def test_list_shows_updated_date(client, make_user):
    with time_machine.travel(dt.datetime(2026, 12, 9, 6, 0, tzinfo=dt.timezone.utc)):
        KnowledgeArticleFactory(title="Hajj fee")
    client.force_login(make_user(perms=[VIEW]))
    assert "9 Dec 2026" in client.get("/knowledge/").content.decode()


def test_form_uses_sections_and_side_column(client, make_user):
    client.force_login(make_user(perms=EDIT))
    page = client.get("/knowledge/new/").content.decode()
    assert page.count("mf-form-sec") >= 4
    assert "mf-form-foot--sticky" in page
    assert 'rows="12"' in page
    side = page.split('class="mf-form-stack kb-form__side"', 1)[1]
    assert 'id="id_status"' in side and 'data-module="option-filter"' in side


def test_detail_sections_are_cards(client, make_user):
    article = KnowledgeArticleFactory()
    client.force_login(make_user(perms=[VIEW]))
    page = client.get(f"/knowledge/{article.pk}/").content.decode()
    assert '<article class="card mf-card kb-article"' in page
    assert page.count('<section class="card mf-card"') == 2


def test_list_rows_have_details_button(client, make_user):
    article = KnowledgeArticleFactory(title="Saudi visa")
    client.force_login(make_user(perms=[VIEW]))
    page = client.get("/knowledge/").content.decode()
    assert (
        f'class="btn btn-sm btn-outline-primary kb-list__open" href="/knowledge/{article.pk}/"'
        in page
    )
    assert "Open Saudi visa" in page


def test_detail_puts_green_edit_beside_delete(client, make_user):
    article = KnowledgeArticleFactory()
    client.force_login(make_user(perms=EDIT))
    page = client.get(f"/knowledge/{article.pk}/").content.decode()
    actions = page.split('class="kb-actions"', 1)[1]
    assert f'class="btn btn-outline-success" href="/knowledge/{article.pk}/edit/"' in actions
    assert "Delete article" in actions
    assert 'class="btn btn-outline-primary" href="/knowledge/"' in page
