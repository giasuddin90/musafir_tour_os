"""Template context shared by every page."""

from typing import Any

from django.http import HttpRequest
from django.utils.functional import SimpleLazyObject


def app_context(request: HttpRequest) -> dict[str, Any]:
    """Expose the company profile lazily (only queried when a template uses it)."""

    def _company() -> Any:
        from company.services import get_profile

        return get_profile()

    return {"company": SimpleLazyObject(_company)}
