"""Core JSON endpoints (contracts/ajax.md Notifications) and the company logo file."""

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import FileResponse, Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST

from core import services
from core.models import Notification


def _row(n: Notification) -> dict[str, object]:
    return {
        "id": n.pk,
        "kind": n.kind,
        "text": n.text,
        "url": n.url,
        "is_read": n.is_read,
        "created_at": n.created_at.isoformat(),
    }


@login_required
@require_GET
def notifications(request: HttpRequest) -> JsonResponse:
    """`GET /api/notifications/?unread=1` → latest 20 and the unread count."""
    qs = Notification.objects.filter(user=request.user)
    unread_count = qs.filter(is_read=False).count()
    if request.GET.get("unread") == "1":
        qs = qs.filter(is_read=False)
    return JsonResponse({"unread_count": unread_count, "results": [_row(n) for n in qs[:20]]})


@login_required
@require_POST
def notification_read(request: HttpRequest, pk: int) -> HttpResponse:
    """Mark one notification read (JSON for JS; redirect to its link for plain forms)."""
    notification = Notification.objects.filter(user=request.user, pk=pk).first()
    if notification is None:
        raise Http404
    services.mark_read(request.user, pk)
    if request.headers.get("Accept", "").startswith("application/json"):
        return JsonResponse({"ok": True})
    return redirect(notification.url or "core:notification-list")


@login_required
@require_POST
def notifications_read_all(request: HttpRequest) -> HttpResponse:
    """Mark every notification read."""
    count = services.mark_read(request.user)
    if request.headers.get("Accept", "").startswith("application/json"):
        return JsonResponse({"ok": True, "count": count})
    return redirect("core:notification-list")


@login_required
@require_GET
def notification_list(request: HttpRequest) -> HttpResponse:
    """All of the user's notifications, or only the unread ones (works without JavaScript)."""
    qs = Notification.objects.filter(user=request.user)
    unread_count = qs.filter(is_read=False).count()
    unread_only = request.GET.get("unread") == "1"
    if unread_only:
        qs = qs.filter(is_read=False)
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    return render(
        request,
        "core/notifications.html",
        {"page_obj": page, "unread_count": unread_count, "unread_only": unread_only},
    )


@require_GET
def company_logo(request: HttpRequest) -> FileResponse:
    """The company logo, used on print layouts and share pages."""
    from company.services import get_profile

    profile = get_profile()
    if not profile.logo:
        raise Http404
    return FileResponse(profile.logo.open("rb"))
