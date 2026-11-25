"""Core middleware: request actor context and the `X-Robots-Tag: noindex` header (Constitution IX)."""

from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

from core.context import ActorMeta, _current, client_ip


class RequestContextMiddleware:
    """Expose the signed-in user, IP and user agent to services and the audit trail."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        user = getattr(request, "user", None)
        meta = ActorMeta(
            user=user if user is not None and user.is_authenticated else None,
            ip_address=client_ip(request.META),
            user_agent=request.META.get("HTTP_USER_AGENT", "")[:255],
        )
        token = _current.set(meta)
        try:
            return self.get_response(request)
        finally:
            _current.reset(token)


class NoIndexMiddleware:
    """Release 1 has no public pages: every response tells search engines not to index it."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        response["X-Robots-Tag"] = "noindex, nofollow"
        return response
