"""Core pages: dashboard home, health check and robots.txt."""

from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db import connection
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET


@require_GET
def healthz(request: HttpRequest) -> JsonResponse:
    """Report database and cache/broker reachability without exposing any data (research R21)."""
    status = {"db": "ok", "redis": "ok"}
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        status["db"] = "error"
    try:
        cache.set("healthz", "1", 5)
        if cache.get("healthz") != "1":
            status["redis"] = "error"
    except Exception:
        status["redis"] = "error"
    code = 200 if all(v == "ok" for v in status.values()) else 503
    return JsonResponse(status, status=code)


@require_GET
def robots_txt(request: HttpRequest) -> HttpResponse:
    """Release 1 has no public pages, so everything is disallowed (Constitution IX)."""
    return HttpResponse("User-agent: *\nDisallow: /\n", content_type="text/plain")


@login_required
@require_GET
def home(request: HttpRequest) -> HttpResponse:
    """Staff dashboard: a short summary of the signed-in user's work."""
    from core.dashboard import dashboard_context

    if hasattr(request.user, "investor") and not request.user.get_all_permissions():
        return redirect("investments:portal")  # investors only ever see their own portal (FR-061a)
    return render(request, "core/home.html", dashboard_context(request.user))
