"""ZKTeco ADMS push endpoints (`/iclock/…`) for the F22 fingerprint terminal.

The device, not a person, calls these, so there is no sign-in and no CSRF token. The protocol has
no signature either: a request is accepted only for a registered, active serial number (and, when
set, from the device's pinned IP). Like the messaging webhooks, the view only stores what arrived
and hands the attendance work to a Celery task.
"""

from __future__ import annotations

import logging

from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from core.context import client_ip
from hr import adms, services
from hr.models import BiometricDevice

logger = logging.getLogger(__name__)


def _text(body: str, status: int = 200) -> HttpResponse:
    return HttpResponse(body, status=status, content_type="text/plain; charset=utf-8")


def _device(request: HttpRequest) -> tuple[BiometricDevice | None, str | None]:
    ip = client_ip(request.META)
    device = services.device_for_push(request.GET.get("SN", ""), ip)
    if device is None:
        # The serial is printed on the device, not personal data, so it is safe to log.
        logger.warning("ADMS request refused: serial=%r ip=%s", request.GET.get("SN", "")[:40], ip)
    return device, ip


@csrf_exempt
@require_http_methods(["GET", "POST"])
def cdata(request: HttpRequest) -> HttpResponse:
    """Handshake (GET) and data upload (POST)."""
    device, ip = _device(request)
    if device is None:
        return _text("UNKNOWN DEVICE", status=404)
    if request.method == "GET":
        services.mark_device_seen(device, ip)
        return _text(adms.handshake_options(device.serial_number, device.attlog_stamp))
    stamp = request.GET.get("Stamp", "")
    if request.GET.get("table", "").upper() != adms.ATTLOG:
        services.mark_device_seen(device, ip)
        return _text(adms.OK)
    punches = adms.parse_attlog(request.body.decode("utf-8", errors="replace"))
    with transaction.atomic():
        days = services.store_punches(device, punches)
        services.mark_device_seen(device, ip, stamp)
    if days:
        from hr.tasks import rebuild_attendance_days

        payload = [[code, day.isoformat()] for code, day in days]
        transaction.on_commit(lambda: rebuild_attendance_days.delay(payload))
    return _text(f"OK: {len(punches)}")


@csrf_exempt
@require_http_methods(["GET", "POST"])
def poll(request: HttpRequest) -> HttpResponse:
    """`getrequest` (command poll), `devicecmd` (command result) and `ping`: no commands are sent."""
    device, ip = _device(request)
    if device is None:
        return _text("UNKNOWN DEVICE", status=404)
    services.mark_device_seen(device, ip)
    return _text(adms.OK)
