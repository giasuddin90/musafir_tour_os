"""`next` redirects stay on this site (no open redirect)."""

import pytest
from django.test import RequestFactory

from core.http import redirect_to_next, safe_next_url

# Each one points to another host, or would once a browser cleans it up.
OUTSIDE = [
    "https://evil.example/",
    "//evil.example/",
    "/\\evil.example/",
    "\\\\evil.example/",
    "/\t/evil.example/",
    "javascript:alert(1)",
]
LOCAL = ["/", "/leads/?lead=1", "http://testserver/follow-ups/"]


@pytest.mark.parametrize("target", LOCAL)
def test_local_next_is_kept(rf: RequestFactory, target: str) -> None:
    assert safe_next_url(rf.post("/x/", {"next": target})) == target


@pytest.mark.parametrize("target", [*OUTSIDE, ""])
def test_outside_or_missing_next_is_dropped(rf: RequestFactory, target: str) -> None:
    assert safe_next_url(rf.post("/x/", {"next": target})) == ""


def test_get_request_reads_query_string(rf: RequestFactory) -> None:
    assert safe_next_url(rf.get("/x/", {"next": "/hr/"})) == "/hr/"
    assert safe_next_url(rf.get("/x/", {"next": "https://evil.example/"})) == ""


def test_https_request_refuses_plain_http_next(rf: RequestFactory) -> None:
    request = rf.post("/x/", {"next": "http://testserver/hr/"}, secure=True)
    assert safe_next_url(request) == ""


def test_redirect_to_next_or_fallback(rf: RequestFactory) -> None:
    assert redirect_to_next(rf.post("/x/", {"next": "/hr/"}), "/fallback/")["Location"] == "/hr/"
    bad = rf.post("/x/", {"next": "https://evil.example/"})
    assert redirect_to_next(bad, "/fallback/")["Location"] == "/fallback/"
    # The fallback takes anything `redirect()` does: a URL name with arguments.
    response = redirect_to_next(bad, "crm:lead-detail", pk="0b8a3c1e-0000-4000-8000-000000000000")
    assert response["Location"] == "/leads/0b8a3c1e-0000-4000-8000-000000000000/"


def test_next_is_never_resolved_as_url_name(rf: RequestFactory) -> None:
    # A relative `next` is a path, not a URL name to reverse (no 500 on NoReverseMatch).
    response = redirect_to_next(rf.post("/x/", {"next": "home"}), "/fallback/")
    assert response["Location"] == "home"
