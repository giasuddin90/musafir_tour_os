"""Knowledge seed: role permissions and the sample articles (add-only)."""

import pytest

from core.seed import seed_roles
from knowledge.constants import ArticleKind, ArticleStatus, Language
from knowledge.models import KnowledgeArticle
from knowledge.seed import DEMO_ARTICLES, ensure_demo_articles, seed

pytestmark = pytest.mark.django_db
VIEW = "knowledge.view_knowledgearticle"
CHANGE = "knowledge.change_knowledgearticle"


def test_roles_get_knowledge_permissions():
    roles = seed_roles()

    def perms(name):
        return {f"knowledge.{p.codename}" for p in roles[name].group.permissions.all()} & {
            VIEW,
            CHANGE,
        }

    for name in ["Management/Owner", "Sales Manager", "Operations Officer"]:
        assert perms(name) == {VIEW, CHANGE}, name
    for name in [
        "Sales Executive",
        "Accounts Officer",
        "Vendor Manager",
        "HR Officer",
        "Customer Support",
    ]:
        assert perms(name) == {VIEW}, name
    assert perms("Investor") == set()


def test_sample_articles_are_added_once_and_cover_every_choice():
    assert ensure_demo_articles() == len(DEMO_ARTICLES) == 20
    assert ensure_demo_articles() == 0
    articles = KnowledgeArticle.objects.all()
    assert all(a.title.endswith("(sample)") for a in articles)
    assert {a.kind for a in articles} == set(ArticleKind.values)
    assert {a.language for a in articles} == set(Language.values)
    assert {a.status for a in articles} == set(ArticleStatus.values)
    assert any(a.is_expired for a in articles)
    assert KnowledgeArticle.objects.current().count() < articles.count()
    umrah = articles.get(title="Saudi Umrah visa documents (sample)")
    assert [c.code for c in umrah.countries.all()] == ["SA"]


def test_seed_keeps_edits_and_skips_without_demo():
    class Out:
        def __init__(self):
            self.lines = []

        def write(self, text):
            self.lines.append(text)

    out = Out()
    seed({"demo": False}, out)
    assert KnowledgeArticle.objects.count() == 0 and out.lines == []
    seed({"demo": True}, out)
    first = KnowledgeArticle.objects.get(title=DEMO_ARTICLES[0][0])
    first.body = "Edited by staff"
    first.save()
    first.soft_delete()
    seed({"demo": True}, out)
    assert KnowledgeArticle.all_objects.get(pk=first.pk).body == "Edited by staff"
    assert KnowledgeArticle.all_objects.count() == len(DEMO_ARTICLES)
