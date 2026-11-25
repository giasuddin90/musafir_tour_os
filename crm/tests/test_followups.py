"""T060: follow-up reminders and overdue alerts."""

import datetime as dt

import pytest
from django.utils import timezone

from core.models import Notification
from crm.models import FollowUp
from crm.services import create_follow_up, notify_overdue_follow_ups, send_follow_up_reminders
from customers.tests.factories import CustomerFactory

pytestmark = pytest.mark.django_db


def test_reminder_then_overdue_once(make_user, time_machine):
    user = make_user()
    time_machine.move_to(dt.datetime(2026, 11, 24, 14, 0, tzinfo=timezone.get_current_timezone()))
    due = timezone.now() + dt.timedelta(hours=1)
    follow_up = create_follow_up({"customer": CustomerFactory(), "due_at": due}, user)
    assert send_follow_up_reminders() == 0
    time_machine.move_to(due - dt.timedelta(minutes=20))
    assert send_follow_up_reminders() == 1
    assert send_follow_up_reminders() == 0
    assert not FollowUp.objects.overdue(timezone.now()).exists()
    time_machine.move_to(due + dt.timedelta(minutes=1))
    assert list(FollowUp.objects.overdue(timezone.now())) == [follow_up]
    assert notify_overdue_follow_ups() == 1
    Notification.objects.update(is_read=True)
    assert notify_overdue_follow_ups() == 0
    assert Notification.objects.filter(kind="FOLLOW_UP_OVERDUE", user=user).count() == 1
