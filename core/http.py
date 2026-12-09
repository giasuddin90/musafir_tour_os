"""Small HTTP helpers shared by views."""

from __future__ import annotations

from typing import Any

from django.http import HttpRequest, HttpResponseRedirect
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme


def safe_next_url(request: HttpRequest) -> str:
    """The request's ``next`` URL when it stays on this site, else ``""``.

    Read from the POST body for a POST and from the query string otherwise. Anything that
    could send a signed-in user to another host (full URLs, ``//host``, backslash tricks,
    ``javascript:``) is dropped, so a crafted form or link can't be used as an open redirect.
    """
    data = request.POST if request.method == "POST" else request.GET
    target = data.get("next", "")
    if url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return target
    return ""


def redirect_to_next(
    request: HttpRequest, fallback: Any, *args: Any, **kwargs: Any
) -> HttpResponseRedirect:
    """Redirect to a safe ``next`` URL, else to ``fallback``.

    ``fallback`` (with ``args``/``kwargs``) takes anything ``redirect()`` does: a URL, a URL
    name or a model. ``next`` itself is only ever used as a URL, never reversed as a URL name.
    """
    target = safe_next_url(request)
    if target:
        return HttpResponseRedirect(target)
    return redirect(fallback, *args, **kwargs)
