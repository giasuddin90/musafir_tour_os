"""Sign-in, sign-out and own account (contracts/routes.md Auth)."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST

from core.context import client_ip
from core.exceptions import DomainError
from users import services
from users.forms import MeForm, OwnPasswordForm, SignInForm


@sensitive_post_parameters("password")
@require_http_methods(["GET", "POST"])
def sign_in(request: HttpRequest) -> HttpResponse:
    """Email + password; 10 failures in 15 minutes lock that email + IP for 15 minutes."""
    if request.user.is_authenticated:
        return redirect("core:home")
    form = SignInForm(request.POST or None)
    error = ""
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"].strip().lower()
        ip = client_ip(request.META)
        if services.is_sign_in_locked(email, ip):
            error = _("Too many failed attempts. Sign-in is locked for 15 minutes.")
        else:
            user = authenticate(request, username=email, password=form.cleaned_data["password"])
            if user is None:
                locked = services.register_failed_sign_in(email, ip)
                error = (
                    _("Too many failed attempts. Sign-in is locked for 15 minutes.")
                    if locked
                    else _("Email or password is not correct.")
                )
            else:
                services.clear_failed_sign_ins(email, ip)
                login(request, user)
                target = request.GET.get("next", "")
                if not url_has_allowed_host_and_scheme(
                    target, {request.get_host()}, request.is_secure()
                ):
                    target = ""
                return redirect(target or "core:home")
    context = {"form": form, "error": error, "greeting": services.sign_in_greeting()}
    return render(request, "users/sign_in.html", context, status=200)


@require_POST
def sign_out(request: HttpRequest) -> HttpResponse:
    """Sign out (POST only)."""
    logout(request)
    return redirect("users:sign-in")


@login_required
@require_http_methods(["GET", "POST"])
def me(request: HttpRequest) -> HttpResponse:
    """Own name and mobile."""
    form = MeForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Your profile was saved."))
        return redirect("users:me")
    return render(request, "users/me.html", {"form": form})


@login_required
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def password_change(request: HttpRequest) -> HttpResponse:
    """Change own password; other sessions end."""
    form = OwnPasswordForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            services.change_own_password(
                request.user,
                form.cleaned_data["current_password"],
                form.cleaned_data["new_password1"],
                request.session.session_key,
            )
        except DomainError as err:
            form.add_error("current_password", err.message)
        else:
            update_session_auth_hash(request, request.user)  # type: ignore[arg-type]
            messages.success(request, _("Your password was changed."))
            return redirect("users:me")
    return render(request, "users/password_change.html", {"form": form})
