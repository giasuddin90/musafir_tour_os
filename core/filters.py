"""Removable filter chips for list pages (the shared `mf-chips` toolbar row)."""

from __future__ import annotations

from collections.abc import Iterable

from django.http import HttpRequest


def query_without(request: HttpRequest, key: str) -> str:
    """This page's query string minus one parameter (and the page number), with a leading `?`."""
    params = request.GET.copy()
    params.pop(key, None)
    params.pop("page", None)
    return f"?{params.urlencode()}"


def filter_chips(request: HttpRequest, labels: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    """(label, link without that filter) for each (label, query parameter) in use."""
    return [(label, query_without(request, key)) for label, key in labels]
