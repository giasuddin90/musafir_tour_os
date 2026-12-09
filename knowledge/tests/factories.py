"""Knowledge base factories."""

import factory

from knowledge.constants import ArticleKind, ArticleStatus, Language
from knowledge.models import KnowledgeArticle


class KnowledgeArticleFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = KnowledgeArticle

    title = factory.Sequence(lambda n: f"Article {n}")
    kind = ArticleKind.FAQ
    language = Language.EN
    status = ArticleStatus.PUBLISHED
    body = "Sample answer."
