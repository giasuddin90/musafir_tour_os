"""`page_query` keeps the other query parameters and sets one page parameter."""

from django.template import Context, Template
from django.test import RequestFactory


def test_page_query_sets_its_parameter_and_keeps_the_rest():
    request = RequestFactory().get("/vendors/1/", {"page": "3", "q": "air"})
    out = Template("{% load core_tags %}{% page_query 'dues_page' 2 %}").render(
        Context({"request": request})
    )
    assert out.startswith("?") and "dues_page=2" in out and "page=3" in out and "q=air" in out
