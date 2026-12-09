"""Knowledge base choices."""

from django.db import models
from django.utils.translation import gettext_lazy as _


class ArticleKind(models.TextChoices):
    """What an article is about."""

    VISA_RULE = "VISA_RULE", _("Visa rule")
    PACKAGE = "PACKAGE", _("Package")
    FEE = "FEE", _("Fee")
    FAQ = "FAQ", _("FAQ")
    POLICY = "POLICY", _("Policy")


class ArticleStatus(models.TextChoices):
    """Only published articles are shown to readers and used for answers."""

    DRAFT = "DRAFT", _("Draft")
    PUBLISHED = "PUBLISHED", _("Published")


class Language(models.TextChoices):
    """The language an article is written in."""

    EN = "EN", _("English")
    BN = "BN", _("Bangla")
