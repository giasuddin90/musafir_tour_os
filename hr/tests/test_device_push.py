"""ZKTeco ADMS (cloud push) for the F22 terminal: handshake, punch upload, day rebuild, alerts, pages."""

from datetime import date, time

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from hr import adms, services
from hr.constants import AttendanceSource, AttendanceStatus
from hr.models import AttendancePunch, AttendanceRecord, BiometricDevice

pytestmark = pytest.mark.django_db

SN = "CQUJ221260012"


@pytest.fixture
def device(branch):
    return BiometricDevice.objects.create(name="Dhaka front desk", serial_number=SN, branch=branch)


@pytest.fixture
def push(django_capture_on_commit_callbacks):
    """A client that, like the device, never sends a CSRF token; on-commit tasks run at once."""
    client = Client(enforce_csrf_checks=True)
    send = client.generic

    def generic(*args, **kwargs):
        with django_capture_on_commit_callbacks(execute=True):
            return send(*args, **kwargs)

    client.generic = generic
    return client


def _upload(push, body, table="ATTLOG", sn=SN, stamp="9999"):
    return push.post(
        f"/iclock/cdata?SN={sn}&table={table}&Stamp={stamp}",
        data=body,
        content_type="text/plain",
    )


# --------------------------------------------------------------------------- protocol parsing


def test_parse_attlog_reads_tab_separated_lines_and_skips_bad_ones():
    body = (
        "MT-001\t2026-11-24 09:12:05\t0\t1\t0\t0\t0\n"
        "\n"
        "broken line\n"
        "MT-002\t2026-13-40 09:12:05\t0\t1\n"
        "MT-002\t2026-11-24 18:01:00\t1\t15\t\n"
    )
    punches = adms.parse_attlog(body)
    assert [(p.code, p.punched_at.isoformat(), p.state, p.verify) for p in punches] == [
        ("MT-001", "2026-11-24T09:12:05", 0, 1),
        ("MT-002", "2026-11-24T18:01:00", 1, 15),
    ]


def test_handshake_text_lists_the_push_options():
    text = adms.handshake_options(SN, stamp="")
    assert text.startswith(f"GET OPTION FROM: {SN}\n")
    for line in (
        "ATTLOGStamp=None",
        "OPERLOGStamp=9999",
        "Realtime=1",
        "TransFlag=TransData AttLog",
    ):
        assert line in text, line
    assert "ATTLOGStamp=1234" in adms.handshake_options(SN, stamp="1234")


# --------------------------------------------------------------------------- endpoints


def test_handshake_from_registered_device(push, now, device):
    response = push.get(f"/iclock/cdata?SN={SN}&options=all&pushver=2.4.1")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/plain")
    assert f"GET OPTION FROM: {SN}" in response.content.decode()
    device.refresh_from_db()
    assert device.last_seen_at == timezone.now()
    assert device.last_ip == "127.0.0.1"


def test_unknown_or_inactive_device_is_refused(push, now, device):
    assert push.get("/iclock/cdata?SN=NOT-OURS&options=all").status_code == 404
    assert push.get("/iclock/cdata?options=all").status_code == 404
    assert _upload(push, "MT-001\t2026-11-24 09:00:00\t0\t1", sn="NOT-OURS").status_code == 404
    device.is_active = False
    device.save()
    assert push.get(f"/iclock/getrequest?SN={SN}").status_code == 404
    assert AttendancePunch.objects.count() == 0


def test_device_locked_to_an_ip_refuses_other_addresses(push, now, device):
    device.allowed_ip = "203.0.113.7"
    device.save()
    assert push.get(f"/iclock/getrequest?SN={SN}").status_code == 404
    ok = push.get(f"/iclock/getrequest?SN={SN}", HTTP_X_FORWARDED_FOR="203.0.113.7")
    assert ok.status_code == 200


def test_command_poll_and_command_reply_answer_ok(push, now, device):
    assert push.get(f"/iclock/getrequest?SN={SN}").content == b"OK"
    reply = push.post(f"/iclock/devicecmd?SN={SN}", data="ID=1&Return=0", content_type="text/plain")
    assert reply.content == b"OK"
    assert push.get(f"/iclock/ping?SN={SN}").content == b"OK"
    assert push.get(f"/iclock/cdata.aspx?SN={SN}&options=all").status_code == 200


def test_attendance_upload_saves_punches_and_builds_the_day(push, now, device, make_employee):
    emp = make_employee("Imran Hossain")  # code MT-001, shift 09:30–18:00
    body = (
        f"{emp.code}\t2026-11-24 09:41:10\t0\t1\t0\t0\t0\n"
        f"{emp.code}\t2026-11-24 13:05:00\t0\t1\t0\t0\t0\n"
        f"{emp.code}\t2026-11-24 17:30:00\t1\t1\t0\t0\t0\n"
    )
    response = _upload(push, body, stamp="5021")
    assert response.status_code == 200
    assert response.content == b"OK: 3"
    assert AttendancePunch.objects.filter(device=device).count() == 3
    record = AttendanceRecord.objects.get(employee=emp, date=now)
    assert (record.check_in, record.check_out) == (time(9, 41, 10), time(17, 30))
    assert record.status == AttendanceStatus.LATE
    assert record.left_early is True
    assert record.source == AttendanceSource.BIOMETRIC
    device.refresh_from_db()
    assert device.attlog_stamp == "5021"
    assert "ATTLOGStamp=5021" in push.get(f"/iclock/cdata?SN={SN}&options=all").content.decode()


def test_same_upload_twice_is_stored_once(push, now, device, make_employee):
    emp = make_employee()
    body = f"{emp.code}\t2026-11-24 09:20:00\t0\t1\n"
    _upload(push, body)
    assert _upload(push, body).content == b"OK: 1"
    assert AttendancePunch.objects.count() == 1


def test_punches_arriving_one_by_one_keep_the_first_check_in(push, now, device, make_employee):
    emp = make_employee()
    _upload(push, f"{emp.code}\t2026-11-24 09:20:00\t0\t1\n")
    record = AttendanceRecord.objects.get(employee=emp, date=now)
    assert (record.check_in, record.check_out, record.status) == (
        time(9, 20),
        None,
        AttendanceStatus.PRESENT,
    )
    _upload(push, f"{emp.code}\t2026-11-24 18:10:00\t1\t1\n")
    record.refresh_from_db()
    assert (record.check_in, record.check_out) == (time(9, 20), time(18, 10))


def test_punches_from_two_devices_are_merged(push, now, device, make_employee, branch):
    BiometricDevice.objects.create(name="Back door", serial_number="SECOND01", branch=branch)
    emp = make_employee()
    _upload(push, f"{emp.code}\t2026-11-24 09:10:00\t0\t1\n")
    _upload(push, f"{emp.code}\t2026-11-24 09:10:00\t0\t1\n", sn="SECOND01")
    _upload(push, f"{emp.code}\t2026-11-24 18:30:00\t0\t1\n", sn="SECOND01")
    record = AttendanceRecord.objects.get(employee=emp, date=now)
    assert (record.check_in, record.check_out) == (time(9, 10), time(18, 30))


def test_manual_entry_is_not_overwritten_by_the_device(push, now, device, make_employee):
    emp = make_employee()
    services.record_attendance(emp, now, check_in=time(9, 0), note="Card reader was off")
    _upload(push, f"{emp.code}\t2026-11-24 10:15:00\t0\t1\n")
    record = AttendanceRecord.objects.get(employee=emp, date=now)
    assert (record.check_in, record.source) == (time(9, 0), AttendanceSource.MANUAL)
    assert AttendancePunch.objects.count() == 1


def test_unknown_ids_future_and_pre_joining_punches_are_kept_but_not_counted(
    push, now, device, make_employee
):
    emp = make_employee(joined_on=date(2026, 11, 1))
    body = (
        "9999\t2026-11-24 09:00:00\t0\t1\n"
        f"{emp.code}\t2026-11-25 09:00:00\t0\t1\n"
        f"{emp.code}\t2026-10-20 09:00:00\t0\t1\n"
    )
    assert _upload(push, body).content == b"OK: 3"
    assert AttendancePunch.objects.count() == 3
    assert AttendanceRecord.objects.count() == 0


def test_other_tables_are_acknowledged_and_ignored(push, now, device):
    response = _upload(push, "USER PIN=1\tName=Imran\n", table="OPERLOG")
    assert response.content == b"OK"
    assert AttendancePunch.objects.count() == 0


def test_rebuild_days_skips_days_without_punches(now, make_employee):
    emp = make_employee()
    assert services.rebuild_attendance_from_punches([(emp.code, now)]) == 0


# --------------------------------------------------------------------------- silent device alert


def test_silent_device_alerts_hr_once_a_day(time_machine, device, hr_officer):
    from core.models import Notification

    time_machine.move_to("2026-11-24 11:00 +06:00", tick=False)  # Tuesday
    BiometricDevice.objects.filter(pk=device.pk).update(
        last_seen_at=timezone.now() - timezone.timedelta(hours=2)
    )
    assert services.alert_silent_devices() == 1
    assert services.alert_silent_devices() == 0
    note = Notification.objects.get(user=hr_officer)
    assert "Dhaka front desk" in note.text
    assert note.url == reverse("hr:device-list")


def test_no_alert_for_a_device_seen_recently_or_on_the_weekend(time_machine, device, hr_officer):
    time_machine.move_to("2026-11-24 11:00 +06:00", tick=False)
    BiometricDevice.objects.filter(pk=device.pk).update(last_seen_at=timezone.now())
    assert services.alert_silent_devices() == 0
    time_machine.move_to("2026-11-27 11:00 +06:00", tick=False)  # Friday = weekly off
    BiometricDevice.objects.filter(pk=device.pk).update(last_seen_at=None)
    assert services.alert_silent_devices() == 0


def test_never_connected_device_counts_as_silent(time_machine, device, hr_officer):
    time_machine.move_to("2026-11-24 11:00 +06:00", tick=False)
    assert services.alert_silent_devices() == 1


def test_silent_device_task_runs_the_service(time_machine, device, hr_officer):
    from hr.tasks import alert_silent_devices

    time_machine.move_to("2026-11-24 11:00 +06:00", tick=False)
    assert alert_silent_devices() == 1


# --------------------------------------------------------------------------- device pages


def test_device_pages_for_hr(client, now, hr_officer, device, branch):
    client.force_login(hr_officer)
    listing = client.get(reverse("hr:device-list")).content.decode()
    assert "Dhaka front desk" in listing and SN in listing and "Never" in listing
    assert "Allowed IP" in client.get(reverse("hr:device-new")).content.decode()
    response = client.post(
        reverse("hr:device-new"),
        {"name": "Uttara", "serial_number": " ckxx2201 ", "branch": branch.pk, "is_active": "on"},
    )
    assert response.status_code == 302
    created = BiometricDevice.objects.get(name="Uttara")
    assert created.serial_number == "CKXX2201"
    assert client.get(reverse("hr:device-edit", args=[device.pk])).status_code == 200
    attendance = client.get(reverse("hr:attendance")).content.decode()
    assert reverse("hr:device-list") in attendance


def test_device_pages_404_without_permission(client, make_user, device):
    client.force_login(make_user(perms=["hr.view_attendancerecord"]))
    for url in (
        reverse("hr:device-list"),
        reverse("hr:device-new"),
        reverse("hr:device-edit", args=[device.pk]),
    ):
        assert client.get(url).status_code == 404, url


def test_device_list_shows_last_punch(client, now, hr_officer, device, make_employee, push):
    emp = make_employee()
    _upload(push, f"{emp.code}\t2026-11-24 09:20:00\t0\t1\n")
    client.force_login(hr_officer)
    html = client.get(reverse("hr:device-list")).content.decode()
    assert "Last punch" in html and "9:20" in html


def test_upload_without_valid_lines_answers_ok_zero(push, now, device):
    assert _upload(push, "garbage\n\n").content == b"OK: 0"
    assert AttendancePunch.objects.count() == 0


def test_migration_grants_device_permissions_to_hr_settings_roles():
    import importlib

    from django.apps import apps
    from django.contrib.auth.models import Group, Permission

    migration = importlib.import_module("hr.migrations.0003_grant_device_permissions")
    hr_role = Group.objects.create(name="HR role")
    hr_role.permissions.add(Permission.objects.get(codename="change_hrpolicy"))
    sales_role = Group.objects.create(name="Sales role")
    migration.grant(apps, None)
    assert hr_role.permissions.filter(codename="view_biometricdevice").exists()
    assert hr_role.permissions.filter(codename__endswith="biometricdevice").count() == 4
    assert not sales_role.permissions.exists()
    migration.revoke(apps, None)
    assert not hr_role.permissions.filter(codename__endswith="biometricdevice").exists()
    assert hr_role.permissions.filter(codename="change_hrpolicy").exists()
