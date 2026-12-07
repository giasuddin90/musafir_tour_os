"""Celery app and beat schedule (research R2). Stories add their scheduled jobs here."""

import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")

app = Celery("musafir")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    "crm-reassign-unanswered-leads": {
        "task": "crm.tasks.reassign_unanswered_leads",
        "schedule": crontab(minute="*/5"),
    },
    "crm-follow-up-reminders": {
        "task": "crm.tasks.send_follow_up_reminders",
        "schedule": crontab(minute="*/5"),
    },
    "crm-overdue-follow-ups": {
        "task": "crm.tasks.notify_overdue_follow_ups",
        "schedule": crontab(minute="*/5"),
    },
    "messaging-requeue-stuck-events": {
        "task": "messaging.tasks.requeue_stuck_inbound_events",
        "schedule": crontab(minute="*/5"),
    },
    "customers-passport-expiry": {
        "task": "customers.tasks.passport_expiry_alerts",
        "schedule": crontab(hour=8, minute=0),
    },
    "messaging-occasion-greetings": {
        "task": "messaging.tasks.send_occasion_greetings",
        "schedule": crontab(hour=9, minute=0),
    },
    "sales-overdue-invoices": {
        "task": "sales.tasks.notify_overdue_invoices",
        "schedule": crontab(hour=7, minute=30),
    },
    "operations-escalate-overdue-tasks": {
        "task": "operations.tasks.escalate_overdue_tasks",
        "schedule": crontab(minute="*/15"),
    },
    "operations-ticket-time-limits": {
        "task": "operations.tasks.alert_ticket_time_limits",
        "schedule": crontab(minute=5),
    },
    "investments-loan-dues": {
        "task": "investments.tasks.alert_loan_dues",
        "schedule": crontab(hour=8, minute=30),
    },
    "hr-silent-attendance-devices": {
        "task": "hr.tasks.alert_silent_devices",
        "schedule": crontab(minute=0, hour="10-18"),
    },
    "vendors-due-alerts": {
        "task": "vendors.tasks.alert_vendor_dues",
        "schedule": crontab(hour=8, minute=15),
    },
}
