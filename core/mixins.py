"""View mixins: permission checks and data-scoped object lookups (research R3, Constitution VI)."""

from __future__ import annotations

from typing import Any

from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse

from core.exceptions import DomainError


class ModulePermissionRequiredMixin(LoginRequiredMixin):
    """Require signed-in user + every permission in `permission_required`.

    A missing permission answers 404 (the page "does not exist" for that role, US6-9).
    """

    permission_required: tuple[str, ...] | str = ()

    def get_permission_required(self) -> tuple[str, ...]:
        """Permissions as a tuple."""
        perms = self.permission_required
        return (perms,) if isinstance(perms, str) else tuple(perms)

    def has_permission(self) -> bool:
        """True when the user holds every required permission."""
        return self.request.user.has_perms(self.get_permission_required())  # type: ignore[attr-defined]

    def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> Any:
        """Redirect anonymous users to sign in; hide pages the user may not open."""
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not self.has_permission():
            raise Http404
        return super().dispatch(request, *args, **kwargs)


class ScopedObjectMixin:
    """`get_queryset()` returns only rows inside the user's data level; others 404."""

    model: Any = None

    def get_queryset(self) -> Any:
        """Scoped queryset of `model`."""
        return self.model.objects.visible_to(self.request.user)  # type: ignore[attr-defined]


class DomainErrorJSONMixin:
    """Turn DomainError into the JSON error body of contracts/ajax.md."""

    def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        """Catch DomainError and PermissionDenied."""
        try:
            return super().dispatch(request, *args, **kwargs)  # type: ignore[misc,no-any-return]
        except DomainError as err:
            return JsonResponse(err.as_dict(), status=err.status_code)
        except PermissionDenied:
            return JsonResponse(
                {"error": {"code": "FORBIDDEN", "message": "Not allowed."}}, status=403
            )


def json_error(code: str, message: str, status: int = 400) -> JsonResponse:
    """A JSON error response in the shared shape."""
    return JsonResponse({"error": {"code": code, "message": message}}, status=status)
