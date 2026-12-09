"""Branded 404, 403 and 500 pages: helpful wording, no staff shell, noindex."""

import pytest
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory
from django.views import defaults

pytestmark = pytest.mark.django_db


def test_404_for_staff_offers_the_dashboard(client, make_user):
    """A signed-in user sees the branded 404 with a way back, without the sidebar."""
    client.force_login(make_user())
    response = client.get("/no-such-page/")
    assert response.status_code == 404
    assert "404.html" in [t.name for t in response.templates]
    html = response.content.decode()
    assert "Page not found" in html
    assert 'href="/"' in html
    assert "app-sidebar" not in html
    assert '<meta name="robots" content="noindex, nofollow">' in html


def test_404_for_a_customer_link_has_no_staff_links(client):
    """Someone without an account (e.g. an old share link) is not pointed at staff pages."""
    response = client.get("/s/i/not-a-real-token/")
    assert response.status_code == 404
    html = response.content.decode()
    assert "Page not found" in html
    assert "ask them for a new one" in html
    assert "Back to dashboard" not in html
    assert "app-sidebar" not in html


def test_403_page(rf_user_request):
    """A refused action renders the branded 403 page."""
    response = defaults.permission_denied(rf_user_request, PermissionDenied())
    assert response.status_code == 403
    assert "You can't do that" in response.content.decode()


def test_500_page_renders_without_a_request_context():
    """Django renders 500.html with an empty context, so it must stand on its own."""
    request = RequestFactory().get("/")
    response = defaults.server_error(request)
    assert response.status_code == 500
    html = response.content.decode()
    assert "Something went wrong on our side" in html
    assert "css/tokens.css" in html


@pytest.fixture
def rf_user_request(make_user):
    """A bare request from a signed-in user, for the default error views."""
    request = RequestFactory().get("/somewhere/")
    request.user = make_user()
    return request
